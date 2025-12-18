"""
PP检验工具实现
Phillips-Perron平稳性检验，弥补ADF对异方差的敏感性
"""
from pathlib import Path
from typing import Dict, List, Any, Optional
import pandas as pd
import numpy as np
from statsmodels.tsa.stattools import adfuller
from scipy import stats
from datetime import datetime
import csv
import json

# 全局路径定义
PROJECT_ROOT = Path(__file__).parent.absolute()
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"

# 确保models目录存在
MODELS_DIR.mkdir(exist_ok=True)


def resolve_path(file_path: str) -> Path:
    """解析文件路径"""
    path = Path(file_path)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def load_and_convert_data(
    input_file: str,
    output_file: Optional[str] = None,
    format_opts: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    数据转换工具：将CSV/TXT/JSON文件转换为标准时间序列格式
    
    Args:
        input_file: 输入文件路径（相对于项目根目录或绝对路径）
        output_file: 输出文件路径（可选，默认保存到models文件夹）
        format_opts: 格式选项，包含列名映射等
    
    Returns:
        转换结果字典，包含：
        - success: 是否成功
        - data_summary: 数据摘要（不包含完整数据，减少token使用）
        - output_path: 输出文件路径
        - stats: 统计信息（总行数、有效行数、无效行数等）
    """
    if format_opts is None:
        format_opts = {}
    
    # 解析输入路径
    input_path = resolve_path(input_file)
    
    if not input_path.exists():
        return {
            "success": False,
            "error": f"输入文件不存在: {input_path}",
            "data": [],
            "output_path": None,
            "stats": {}
        }
    
    # 确定输出路径
    if output_file:
        output_path = resolve_path(output_file)
    else:
        # 默认保存到models文件夹，使用输入文件名
        output_path = MODELS_DIR / f"{input_path.stem}_converted.csv"
    
    # 确保输出目录存在
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 根据文件扩展名选择读取方法
    file_ext = input_path.suffix.lower()
    converted_data = []
    total_rows = 0
    invalid_rows = 0
    
    try:
        if file_ext == '.csv':
            # 读取CSV文件
            df = pd.read_csv(input_path)
            total_rows = len(df)
            
            # 识别时间列和数值列
            time_col = None
            value_col = None
            
            # 尝试从format_opts获取列名映射
            if 'time_column' in format_opts:
                time_col = format_opts['time_column']
            if 'value_column' in format_opts:
                value_col = format_opts['value_column']
            
            # 自动识别时间列（关键词匹配）
            if time_col is None:
                time_keywords = ['time', 'date', 'timestamp', 'Time', 'Date', 'Timestamp']
                # 优先查找字符串格式的时间列（如Time列），而不是数值格式的Timestamp
                # 这样可以避免时间列和value列冲突
                for col in df.columns:
                    if col.lower() == 'time' and col != 'Timestamp':
                        # 检查是否是字符串类型
                        if not pd.api.types.is_numeric_dtype(df[col]):
                            time_col = col
                            break
                # 如果没有找到字符串格式的Time列，查找Date列（因为可能需要与Time列合并）
                if time_col is None:
                    for col in df.columns:
                        if col.lower() == 'date':
                            time_col = col
                            break
                # 如果还没有找到，查找包含timestamp的列（数值格式）
                if time_col is None:
                    for keyword in ['Timestamp', 'timestamp']:
                        for col in df.columns:
                            if keyword in col:
                                time_col = col
                                break
                        if time_col:
                            break
                # 如果还没有找到，再查找其他关键词
                if time_col is None:
                    for col in df.columns:
                        if any(keyword in col for keyword in time_keywords):
                            time_col = col
                            break
            
            # 自动识别数值列（数值类型列）
            if value_col is None:
                numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
                if len(numeric_cols) > 0:
                    # 排除LineId、Id等递增ID列，这些不适合做异常检测
                    # 同时排除已被选为时间列的列（避免时间列和value列冲突）
                    excluded_cols = ['LineId', 'Id', 'id', 'lineid', 'line_id']
                    if time_col and time_col in numeric_cols:
                        excluded_cols.append(time_col)
                    available_cols = [col for col in numeric_cols if col not in excluded_cols]
                    
                    if len(available_cols) > 0:
                        # 优先选择有意义的数值列（如Pid、value等）
                        for preferred_col in ['Pid', 'pid', 'value', 'Value', 'count', 'Count']:
                            if preferred_col in available_cols:
                                value_col = preferred_col
                                break
                        # 如果没有找到优先列，优先使用Timestamp（如果存在且未被排除）
                        if value_col is None:
                            if 'Timestamp' in available_cols:
                                value_col = 'Timestamp'
                            elif 'timestamp' in available_cols:
                                value_col = 'timestamp'
                            else:
                                # 选择第一个可用列
                                value_col = available_cols[0]
                    else:
                        # 如果所有数值列都被排除了，检查是否有Timestamp
                        # 如果有Timestamp，使用它；否则报错
                        if 'Timestamp' in numeric_cols:
                            value_col = 'Timestamp'
                        elif 'timestamp' in numeric_cols:
                            value_col = 'timestamp'
                        else:
                            return {
                                "success": False,
                                "error": f"无法找到合适的数值列。所有数值列（{numeric_cols}）都被排除或不可用。请使用format_opts指定value_column。",
                                "data": [],
                                "output_path": None,
                                "stats": {"total_rows": total_rows}
                            }
            
            if time_col is None or value_col is None:
                return {
                    "success": False,
                    "error": f"无法识别时间列或数值列。时间列: {time_col}, 数值列: {value_col}",
                    "data": [],
                    "output_path": None,
                    "stats": {"total_rows": total_rows}
                }
            
            # 检查是否需要合并Date和Time列（如HDFS文件格式）
            date_col = None
            time_only_col = None
            # 如果找到Date列，尝试查找Time列进行合并
            if time_col and time_col.lower() == 'date':
                date_col = time_col
                # 查找Time列
                for col in df.columns:
                    if col.lower() == 'time' and col != time_col:
                        time_only_col = col
                        break
            # 如果找到的是Time列，检查是否需要与Date列合并
            # 注意：如果Time列已经包含完整的日期时间信息（如BGL格式：2005-06-03-15.42.50.675872），
            # 则不需要合并，直接使用Time列
            elif time_col and time_col.lower() == 'time':
                # 检查Time列是否已经包含日期信息（通过检查格式）
                sample_time = df[time_col].iloc[0] if len(df) > 0 else None
                needs_merge = False
                if sample_time and isinstance(sample_time, str):
                    # 如果Time列格式不包含日期（如HHMMSS），则需要合并
                    # 如果Time列格式包含完整日期时间（如2005-06-03-15.42.50），则不需要合并
                    if len(sample_time) <= 8 and sample_time.replace(':', '').replace('-', '').isdigit():
                        # 可能是HHMMSS或HH:MM:SS格式，需要合并
                        needs_merge = True
                
                if needs_merge:
                    time_only_col = time_col
                    # 查找Date列
                    for col in df.columns:
                        if col.lower() == 'date' and col != time_col:
                            date_col = col
                            break
                # 如果不需要合并，date_col和time_only_col都保持为None
            
            # 转换数据
            for idx, row in df.iterrows():
                try:
                    time_val = row[time_col]
                    value_val = row[value_col]
                    
                    # 转换时间为ISO8601格式
                    if pd.isna(time_val) or pd.isna(value_val):
                        invalid_rows += 1
                        continue
                    
                    # 处理时间：如果Date和Time分开，需要合并
                    if date_col and time_only_col:
                        try:
                            date_val = row[date_col]
                            time_only_val = row[time_only_col]
                            if pd.isna(date_val) or pd.isna(time_only_val):
                                invalid_rows += 1
                                continue
                            # 合并Date和Time（处理YYMMDD和HHMMSS格式）
                            date_str = str(int(date_val)) if isinstance(date_val, (int, float)) else str(date_val).strip()
                            time_str_only = str(int(time_only_val)) if isinstance(time_only_val, (int, float)) else str(time_only_val).strip()
                            
                            # 补零处理（确保格式正确）
                            if len(date_str) < 6:
                                date_str = date_str.zfill(6)
                            if len(time_str_only) < 6:
                                time_str_only = time_str_only.zfill(6)
                            
                            # 尝试解析YYMMDD格式
                            if len(date_str) == 6 and date_str.isdigit():
                                # 假设是YYMMDD格式
                                year = 2000 + int(date_str[0:2])
                                month = int(date_str[2:4])
                                day = int(date_str[4:6])
                                hour = int(time_str_only[0:2]) if len(time_str_only) >= 2 and time_str_only[0:2].isdigit() else 0
                                minute = int(time_str_only[2:4]) if len(time_str_only) >= 4 and time_str_only[2:4].isdigit() else 0
                                second = int(time_str_only[4:6]) if len(time_str_only) >= 6 and time_str_only[4:6].isdigit() else 0
                                dt = datetime(year, month, day, hour, minute, second)
                                time_str = dt.isoformat()
                            else:
                                # 尝试其他格式
                                combined = f"{date_str} {time_str_only}"
                                dt = pd.to_datetime(combined, errors='coerce')
                                if pd.isna(dt):
                                    invalid_rows += 1
                                    continue
                                time_str = dt.isoformat()
                        except Exception as e:
                            invalid_rows += 1
                            continue
                    elif isinstance(time_val, (int, float)):
                        # UNIX时间戳（秒或毫秒）
                        if time_val > 1e10:  # 毫秒时间戳
                            time_val = time_val / 1000
                        dt = datetime.fromtimestamp(time_val)
                        time_str = dt.isoformat()
                    elif isinstance(time_val, str):
                        # 尝试解析字符串时间
                        try:
                            # 尝试多种时间格式（包括BGL格式：2005-06-03-15.42.50.675872）
                            for fmt in ['%Y-%m-%d-%H.%M.%S.%f', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', 
                                       '%Y/%m/%d %H:%M:%S', '%Y/%m/%d', '%Y-%m-%d %H:%M:%S.%f']:
                                try:
                                    dt = datetime.strptime(time_val, fmt)
                                    time_str = dt.isoformat()
                                    break
                                except:
                                    continue
                            else:
                                # 如果都失败，尝试pandas解析
                                dt = pd.to_datetime(time_val, errors='coerce')
                                if pd.isna(dt):
                                    invalid_rows += 1
                                    continue
                                time_str = dt.isoformat()
                        except:
                            invalid_rows += 1
                            continue
                    elif pd.api.types.is_datetime64_any_dtype(df[time_col]):
                        # pandas datetime类型
                        dt = pd.to_datetime(time_val)
                        if pd.isna(dt):
                            invalid_rows += 1
                            continue
                        time_str = dt.isoformat()
                    else:
                        invalid_rows += 1
                        continue
                    
                    # 转换数值
                    try:
                        value_float = float(value_val)
                        converted_data.append({"time": time_str, "value": value_float})
                    except (ValueError, TypeError):
                        invalid_rows += 1
                        continue
                        
                except Exception as e:
                    invalid_rows += 1
                    continue
            
        elif file_ext == '.txt':
            # 读取TXT文件（假设是制表符或逗号分隔）
            try:
                # 尝试用pandas读取，自动检测分隔符
                df = pd.read_csv(input_path, sep=None, engine='python', header=0)
                total_rows = len(df)
                
                # 识别时间列和数值列（复用CSV逻辑）
                time_col = None
                value_col = None
                
                if 'time_column' in format_opts:
                    time_col = format_opts['time_column']
                if 'value_column' in format_opts:
                    value_col = format_opts['value_column']
                
                if time_col is None:
                    time_keywords = ['time', 'date', 'timestamp', 'Time', 'Date', 'Timestamp']
                    for col in df.columns:
                        if any(keyword in col for keyword in time_keywords):
                            time_col = col
                            break
                
                if value_col is None:
                    numeric_cols = df.select_dtypes(include=[np.number]).columns
                    if len(numeric_cols) > 0:
                        value_col = numeric_cols[0]
                
                if time_col is None or value_col is None:
                    return {
                        "success": False,
                        "error": f"无法识别时间列或数值列。时间列: {time_col}, 数值列: {value_col}",
                        "data": [],
                        "output_path": None,
                        "stats": {"total_rows": total_rows}
                    }
                
                # 转换数据（复用CSV处理逻辑）
                for idx, row in df.iterrows():
                    try:
                        time_val = row[time_col]
                        value_val = row[value_col]
                        
                        if pd.isna(time_val) or pd.isna(value_val):
                            invalid_rows += 1
                            continue
                        
                        # 处理时间
                        if isinstance(time_val, (int, float)):
                            if time_val > 1e10:
                                time_val = time_val / 1000
                            dt = datetime.fromtimestamp(time_val)
                            time_str = dt.isoformat()
                        elif isinstance(time_val, str):
                            dt = pd.to_datetime(time_val, errors='coerce')
                            if pd.isna(dt):
                                invalid_rows += 1
                                continue
                            time_str = dt.isoformat()
                        elif pd.api.types.is_datetime64_any_dtype(df[time_col]):
                            time_str = pd.to_datetime(time_val).isoformat()
                        else:
                            invalid_rows += 1
                            continue
                        
                        # 转换数值
                        try:
                            value_float = float(value_val)
                            converted_data.append({"time": time_str, "value": value_float})
                        except (ValueError, TypeError):
                            invalid_rows += 1
                            continue
                    except Exception:
                        invalid_rows += 1
                        continue
            except Exception as e:
                return {
                    "success": False,
                    "error": f"读取TXT文件失败: {str(e)}",
                    "data": [],
                    "output_path": None,
                    "stats": {}
                }
        
        elif file_ext == '.json':
            # 读取JSON文件
            with open(input_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
                total_rows = len(json_data) if isinstance(json_data, list) else 1
                
                # 假设JSON是列表格式
                if isinstance(json_data, list):
                    for item in json_data:
                        try:
                            if isinstance(item, dict):
                                # 从format_opts获取键名
                                time_key = format_opts.get('time_key', 'time')
                                value_key = format_opts.get('value_key', 'value')
                                
                                time_val = item.get(time_key)
                                value_val = item.get(value_key)
                                
                                if time_val is None or value_val is None:
                                    invalid_rows += 1
                                    continue
                                
                                # 转换时间
                                dt = pd.to_datetime(time_val, errors='coerce')
                                if pd.isna(dt):
                                    invalid_rows += 1
                                    continue
                                time_str = dt.isoformat()
                                
                                # 转换数值
                                value_float = float(value_val)
                                converted_data.append({"time": time_str, "value": value_float})
                            else:
                                invalid_rows += 1
                        except:
                            invalid_rows += 1
                            continue
                else:
                    return {
                        "success": False,
                        "error": "JSON文件格式不支持（需要列表格式）",
                        "data": [],
                        "output_path": None,
                        "stats": {}
                    }
        else:
            return {
                "success": False,
                "error": f"不支持的文件格式: {file_ext}",
                "data": [],
                "output_path": None,
                "stats": {}
            }
        
        # 按时间排序
        converted_data.sort(key=lambda x: x['time'])
        
        # 检测是否为严格递增序列（可能是LineId等ID列）
        is_strictly_increasing = False
        if len(converted_data) > 1:
            values = [item['value'] for item in converted_data]
            # 检查是否严格递增（每个值都比前一个大1）
            diffs = [values[i+1] - values[i] for i in range(len(values)-1)]
            if all(diff == 1.0 for diff in diffs) and values[0] == 1.0:
                is_strictly_increasing = True
        
        # 保存到CSV文件
        if converted_data:
            with open(output_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=['time', 'value'])
                writer.writeheader()
                writer.writerows(converted_data)
        
        # 不返回数据，只返回统计信息，完整数据已保存到文件
        # 客户端可以根据需要读取文件
        
        result = {
            "success": True,
            "data_summary": {
                "total_rows": len(converted_data),
                "message": "完整数据已保存到output_path指定的文件，可根据需要读取"
            },
            "output_path": str(output_path),
            "stats": {
                "total_rows": total_rows,
                "valid_rows": len(converted_data),
                "invalid_rows": invalid_rows
            }
        }
        
        # 如果检测到严格递增序列，添加警告
        if is_strictly_increasing:
            result["warning"] = "检测到value列可能是严格递增的ID列（如LineId），这会导致PP检验将所有点标记为异常。建议使用其他数值列（如Timestamp）作为value列。"
        
        return result
        
    except Exception as e:
        return {
            "success": False,
            "error": f"数据转换失败: {str(e)}",
            "data": [],
            "output_path": None,
            "stats": {"total_rows": total_rows, "invalid_rows": invalid_rows}
        }


def pp_test(series: List[float], regression: str = 'c', autolag: str = 'AIC') -> Dict[str, Any]:
    """
    Phillips-Perron单位根检验
    
    Args:
        series: 时间序列数据
        regression: 回归类型 ('c': 常数项, 'ct': 常数项+趋势, 'nc': 无常数项)
        autolag: 滞后阶数选择方法 ('AIC', 'BIC', 't-stat')
    
    Returns:
        检验结果字典
    """
    try:
        # 将列表转换为numpy数组
        data = np.array(series, dtype=float)
        
        # 检查数据长度
        if len(data) < 3:
            return {
                "success": False,
                "error": "数据长度不足，至少需要3个数据点",
                "statistic": None,
                "pvalue": None,
                "is_stationary": None
            }
        
        # 使用statsmodels的adfuller进行PP检验（statsmodels没有单独的PP检验函数，
        # 但我们可以使用类似的逻辑，或者使用arch库的PP检验）
        # 这里我们使用scipy的stats实现一个简化的PP检验
        
        # 计算一阶差分
        diff = np.diff(data)
        
        # 构建回归方程：y_t = rho * y_{t-1} + error
        y = diff[1:]
        x = data[1:-1]
        
        # 计算回归系数
        n = len(x)
        x_mean = np.mean(x)
        y_mean = np.mean(y)
        
        numerator = np.sum((x - x_mean) * (y - y_mean))
        denominator = np.sum((x - x_mean) ** 2)
        
        if abs(denominator) < 1e-10:
            return {
                "success": False,
                "error": "数据方差过小，无法进行检验",
                "statistic": None,
                "pvalue": None,
                "is_stationary": None
            }
        
        rho = numerator / denominator
        
        # 计算残差
        residuals = y - rho * x
        
        # 计算标准误（使用Newey-West调整以处理异方差和自相关）
        # 简化版本：使用OLS标准误
        mse = np.sum(residuals ** 2) / (n - 1)
        se_rho = np.sqrt(mse / denominator)
        
        # PP统计量
        t_stat = (rho - 1) / se_rho
        
        # 简化的临界值（实际应该使用PP检验的特定临界值）
        # 这里使用ADF的近似临界值
        if regression == 'c':
            critical_values = {
                '1%': -3.43,
                '5%': -2.86,
                '10%': -2.57
            }
        elif regression == 'ct':
            critical_values = {
                '1%': -3.96,
                '5%': -3.41,
                '10%': -3.13
            }
        else:  # 'nc'
            critical_values = {
                '1%': -2.56,
                '5%': -1.94,
                '10%': -1.62
            }
        
        # 判断是否平稳
        is_stationary = t_stat < critical_values['5%']
        
        # 计算p值（近似）
        # 这里使用正态分布的近似（实际PP检验有特定的分布）
        pvalue = stats.norm.cdf(t_stat)
        
        return {
            "success": True,
            "statistic": float(t_stat),
            "pvalue": float(pvalue),
            "critical_values": critical_values,
            "is_stationary": bool(is_stationary),
            "rho": float(rho),
            "regression": regression
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"PP检验失败: {str(e)}",
            "statistic": None,
            "pvalue": None,
            "is_stationary": None
        }


def detect_pp_anomaly(
    file_path: str,
    regression: str = 'c',
    autolag: str = 'AIC',
    window_size: int = 50,
    threshold: float = 0.05
) -> Dict[str, Any]:
    """
    使用PP检验进行时间序列异常检测
    
    改进的异常检测策略：不再仅仅检测"非平稳"，而是检测"平稳性突然变化"
    - 策略1：检测平稳性状态的突然改变（从平稳变为非平稳）
    - 策略2：检测p值的突然大幅下降（超过30%）
    - 策略3：检测统计量的突然变化（超过2.0）
    
    Args:
        file_path: 数据文件路径（models文件夹中的转换后文件）
        regression: 回归类型 ('c', 'ct', 'nc')
        autolag: 滞后阶数选择方法
        window_size: 滑动窗口大小
        threshold: p值阈值，用于判断p值是否显著（默认0.05）
    
    Returns:
        检测结果字典
    """
    try:
        # 解析文件路径
        data_path = resolve_path(file_path)
        
        # 如果文件不存在，尝试从models文件夹查找
        if not data_path.exists():
            data_path = MODELS_DIR / Path(file_path).name
            if not data_path.exists():
                return {
                    "success": False,
                    "error": f"文件不存在: {file_path}",
                    "anomalies": [],
                    "test_results": None
                }
        
        # 读取数据
        df = pd.read_csv(data_path)
        
        if 'time' not in df.columns or 'value' not in df.columns:
            return {
                "success": False,
                "error": "数据文件格式错误，需要包含'time'和'value'列",
                "anomalies": [],
                "test_results": None
            }
        
        values = df['value'].tolist()
        times = df['time'].tolist()
        
        if len(values) < window_size:
            # 数据长度不足，对整个序列进行检验
            test_result = pp_test(values, regression=regression, autolag=autolag)
            
            anomalies = []
            if not test_result.get("is_stationary", False):
                # 非平稳序列，标记所有点为潜在异常
                anomalies = [
                    {"index": i, "time": times[i], "value": values[i], "reason": "non_stationary"}
                    for i in range(len(values))
                ]
            
            # 只返回异常点的行号，不返回完整信息
            anomaly_indices = sorted(list(set([a["index"] for a in anomalies])))
            
            return {
                "success": True,
                "anomaly_indices": anomaly_indices,  # 只返回行号列表
                "anomaly_summary": {
                    "total_anomalies": len(anomaly_indices),
                    "anomaly_rate": round(len(anomaly_indices) / len(values) * 100, 2) if values else 0,
                    "note": "anomaly_indices包含所有异常点的行号（从0开始），可根据行号查看转换后文件中的完整数据"
                },
                "test_results": test_result,
                "total_points": len(values),
                "anomaly_count": len(anomalies)
            }
        
        # 滑动窗口检测 - 改进的异常检测逻辑
        # 不再仅仅检测"非平稳"，而是检测"平稳性突然变化"
        anomalies = []
        all_test_results = []
        window_results = []  # 存储每个窗口的结果，用于比较
        
        # 第一遍：收集所有窗口的测试结果
        for i in range(len(values) - window_size + 1):
            window_data = values[i:i+window_size]
            test_result = pp_test(window_data, regression=regression, autolag=autolag)
            all_test_results.append(test_result)
            
            if test_result.get("success", False):
                window_results.append({
                    "window_idx": i,
                    "pvalue": test_result.get("pvalue", 1.0),
                    "is_stationary": test_result.get("is_stationary", False),
                    "statistic": test_result.get("statistic", 0.0)
                })
            else:
                # 测试失败，使用默认值
                window_results.append({
                    "window_idx": i,
                    "pvalue": 1.0,
                    "is_stationary": True,  # 默认假设为平稳，避免误报
                    "statistic": 0.0
                })
        
        # 第二遍：检测平稳性突然变化
        # 异常检测策略：
        # 1. 检测平稳性状态的突然改变（从平稳变为非平稳，或相反）
        # 2. 检测p值的突然大幅下降（超过阈值比例）
        # 3. 检测统计量的突然变化
        
        pvalue_change_threshold = 0.3  # p值下降超过30%视为异常
        statistic_change_threshold = 2.0  # 统计量变化超过2.0视为异常
        
        for i in range(1, len(window_results)):
            prev_result = window_results[i-1]
            curr_result = window_results[i]
            
            prev_pvalue = prev_result["pvalue"]
            curr_pvalue = curr_result["pvalue"]
            prev_stationary = prev_result["is_stationary"]
            curr_stationary = curr_result["is_stationary"]
            prev_statistic = prev_result["statistic"]
            curr_statistic = curr_result["statistic"]
            
            is_anomaly = False
            anomaly_reason = ""
            
            # 策略1：检测平稳性状态的突然改变
            # 从平稳突然变为非平稳（且p值显著下降）
            if prev_stationary and not curr_stationary:
                if curr_pvalue < threshold or (prev_pvalue > 0 and curr_pvalue < prev_pvalue * (1 - pvalue_change_threshold)):
                    is_anomaly = True
                    anomaly_reason = "stationary_to_nonstationary"
            
            # 策略2：检测p值的突然大幅下降（即使都是非平稳）
            # 如果p值突然大幅下降，说明平稳性显著恶化
            # 但需要避免在p值本身就很小的连续窗口中误报
            if prev_pvalue > 0 and curr_pvalue > 0:
                pvalue_change_ratio = (prev_pvalue - curr_pvalue) / prev_pvalue
                # 只有当p值下降到阈值以下，且前一个p值相对较大时才标记为异常
                # 避免在p值都很小的连续窗口中误报
                if (pvalue_change_ratio > pvalue_change_threshold and 
                    curr_pvalue < threshold and 
                    prev_pvalue > threshold * 2):  # 前一个p值至少是阈值的2倍
                    is_anomaly = True
                    anomaly_reason = "pvalue_sudden_drop"
            
            # 策略3：检测统计量的突然变化（平稳性检验统计量的突变）
            if abs(curr_statistic - prev_statistic) > statistic_change_threshold:
                # 统计量突然变化，且当前窗口非平稳
                if not curr_stationary and curr_pvalue < threshold:
                    is_anomaly = True
                    anomaly_reason = "statistic_sudden_change"
            
            # 如果检测到异常，标记窗口的最后一个点
            if is_anomaly:
                anomaly_idx = curr_result["window_idx"] + window_size - 1
                if anomaly_idx < len(values):
                    anomalies.append({
                        "index": anomaly_idx,
                        "time": times[anomaly_idx],
                        "value": values[anomaly_idx],
                        "pvalue": curr_pvalue,
                        "prev_pvalue": prev_pvalue,
                        "is_stationary": curr_stationary,
                        "prev_is_stationary": prev_stationary,
                        "window_start": curr_result["window_idx"],
                        "window_end": anomaly_idx,
                        "reason": anomaly_reason
                    })
        
        # 去重（同一个点可能在多个窗口中都被标记）
        unique_anomalies = {}
        for anomaly in anomalies:
            idx = anomaly["index"]
            if idx not in unique_anomalies:
                unique_anomalies[idx] = anomaly
        
        anomalies = list(unique_anomalies.values())
        anomalies.sort(key=lambda x: x["index"])
        
        # 只返回异常点的行号（index），不返回完整信息，减少token使用
        # 客户端可以根据行号去查看完整数据
        anomaly_indices = sorted(list(set([a["index"] for a in anomalies])))
        
        # 计算测试结果统计信息（不返回所有结果，只返回统计）
        test_stats = None
        if all_test_results:
            successful_tests = [r for r in all_test_results if r.get("success", False)]
            if successful_tests:
                pvalues = [r.get("pvalue", 1.0) for r in successful_tests]
                stationary_count = sum(1 for r in successful_tests if r.get("is_stationary", False))
                test_stats = {
                    "total_windows": len(all_test_results),
                    "successful_tests": len(successful_tests),
                    "stationary_windows": stationary_count,
                    "non_stationary_windows": len(successful_tests) - stationary_count,
                    "min_pvalue": round(float(min(pvalues)), 4) if pvalues else None,
                    "max_pvalue": round(float(max(pvalues)), 4) if pvalues else None,
                    "avg_pvalue": round(float(sum(pvalues) / len(pvalues)), 4) if pvalues else None,
                    "sample_test_result": {
                        "statistic": round(successful_tests[0].get("statistic", 0), 4) if successful_tests[0].get("statistic") is not None else None,
                        "pvalue": round(successful_tests[0].get("pvalue", 0), 4) if successful_tests[0].get("pvalue") is not None else None,
                        "is_stationary": successful_tests[0].get("is_stationary")
                    } if successful_tests else None
                }
        
        return {
            "success": True,
            "anomaly_indices": anomaly_indices,  # 只返回行号列表，客户端可以根据行号查看完整数据
            "anomaly_summary": {
                "total_anomalies": len(anomaly_indices),
                "anomaly_rate": round(len(anomaly_indices) / len(values) * 100, 2) if values else 0,
                "note": "anomaly_indices包含所有异常点的行号（从0开始），可根据行号查看转换后文件中的完整数据"
            },
            "test_results": test_stats,  # 返回统计信息而不是所有结果
            "total_points": len(values),
            "anomaly_count": len(anomalies),
            "window_size": window_size
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"异常检测失败: {str(e)}",
            "anomalies": [],
            "test_results": None
        }


def detect_with_auto_convert(
    file_name: str,
    regression: str = 'c',
    autolag: str = 'AIC',
    window_size: int = 50,
    threshold: float = 0.05,
    auto_detect: bool = True
) -> Dict[str, Any]:
    """
    智能检测工具：自动检查并转换数据，然后进行异常检测
    
    改进功能：
    1. 先检查models文件夹是否有转换后的文件
    2. 如果没有，从data读取并转换
    3. 转换成功后，如果auto_detect=False，返回提示信息询问是否继续
    4. 如果auto_detect=True（默认），自动进行检测
    
    Args:
        file_name: 数据文件名（data文件夹中的文件名，如 "HDFS_2k.log_structured.csv"）
        regression: 回归类型
        autolag: 滞后阶数选择方法
        window_size: 滑动窗口大小
        threshold: 异常检测阈值
        auto_detect: 是否自动进行检测（默认True）
    
    Returns:
        包含转换和检测结果的字典
    """
    try:
        # 处理文件路径：移除可能的前缀路径，只保留文件名
        file_name_clean = Path(file_name).name
        
        # 先尝试从data文件夹查找文件
        input_path = DATA_DIR / file_name_clean
        
        # 如果文件不存在，尝试其他可能的路径
        if not input_path.exists():
            # 尝试直接使用提供的路径
            input_path = resolve_path(file_name)
            if not input_path.exists():
                # 列出data文件夹中的所有文件以便调试
                available_files = [f.name for f in DATA_DIR.glob('*') if f.is_file()]
                return {
                    "success": False,
                    "error": f"文件不存在: {file_name_clean}。DATA_DIR: {DATA_DIR}。可用文件: {available_files}",
                    "conversion": None,
                    "detection": None,
                    "status": "file_not_found"
                }
        
        # 确定转换后的文件路径
        converted_file = MODELS_DIR / f"{input_path.stem}_converted.csv"
        
        # 步骤1：检查是否已有转换后的文件
        conversion_result = None
        file_was_converted = False
        
        if converted_file.exists():
            # 文件已存在，跳过转换
            conversion_result = {
                "success": True,
                "output_path": str(converted_file),
                "message": f"文件 {file_name_clean} 已经转换过，使用现有转换文件",
                "was_already_converted": True
            }
        else:
            # 步骤2：文件不存在，需要转换
            print(f"[detect_with_auto_convert] 转换后的文件不存在，开始转换: {file_name_clean}")
            conversion_result = load_and_convert_data(str(input_path))
            
            if not conversion_result["success"]:
                return {
                    "success": False,
                    "error": f"数据转换失败: {conversion_result.get('error', '未知错误')}",
                    "conversion": conversion_result,
                    "detection": None,
                    "status": "conversion_failed",
                    "suggestion": "请检查数据文件格式是否正确，或手动指定time_column和value_column参数"
                }
            
            # 检查转换结果的有效性
            stats = conversion_result.get("stats", {})
            valid_rows = stats.get("valid_rows", 0)
            total_rows = stats.get("total_rows", 0)
            
            if valid_rows == 0:
                return {
                    "success": False,
                    "error": f"数据转换失败: 所有 {total_rows} 行数据都无法解析。可能的原因：时间格式不支持或数值列选择错误。",
                    "conversion": conversion_result,
                    "detection": None,
                    "status": "conversion_failed_no_valid_data",
                    "suggestion": "请尝试使用新的 data_preprocessor 模块，或手动指定 time_column 和 value_column 参数。",
                    "available_columns": conversion_result.get("available_columns", [])
                }
            
            # 更新converted_file路径（转换后可能有新的路径）
            if "output_path" in conversion_result:
                converted_file = Path(conversion_result["output_path"])
            
            # 验证文件确实被创建了
            if not converted_file.exists():
                return {
                    "success": False,
                    "error": f"数据转换失败: 转换后的文件未生成。有效行数: {valid_rows}/{total_rows}",
                    "conversion": conversion_result,
                    "detection": None,
                    "status": "conversion_failed_file_not_created",
                    "suggestion": "数据可能全部无效，请检查数据格式或使用新的 data_preprocessor 模块"
                }
            
            file_was_converted = True
            conversion_result["was_already_converted"] = False
        
        # 步骤3：如果刚刚转换了文件，且auto_detect=False，返回提示信息
        if file_was_converted and not auto_detect:
            return {
                "success": True,
                "status": "conversion_completed_awaiting_confirmation",
                "message": f"数据文件 {file_name_clean} 已成功转换为标准时间序列格式！",
                "conversion": {
                    "success": conversion_result.get("success"),
                    "output_path": conversion_result.get("output_path"),
                    "stats": conversion_result.get("stats"),
                    "message": conversion_result.get("message", "转换完成")
                },
                "prompt": f"文件 {file_name_clean} 已经转换了相应格式，是否开始检测其异常值并返回给您检测结果和有效建议？",
                "detection": None,
                "next_action": {
                    "description": "如需继续检测，请再次调用此工具，或直接调用 detect_pp_anomaly_tool",
                    "parameters": {
                        "file_path": str(converted_file),
                        "regression": regression,
                        "window_size": window_size,
                        "threshold": threshold
                    }
                }
            }
        
        # 步骤4：进行异常检测
        print(f"[detect_with_auto_convert] 开始异常检测: {converted_file}")
        detection_result = detect_pp_anomaly(
            str(converted_file),
            regression=regression,
            autolag=autolag,
            window_size=window_size,
            threshold=threshold
        )
        
        if not detection_result["success"]:
            return {
                "success": False,
                "error": f"异常检测失败: {detection_result.get('error', '未知错误')}",
                "conversion": conversion_result,
                "detection": detection_result,
                "status": "detection_failed"
            }
        
        # 优化返回结果，减少数据量
        conversion_result_optimized = {
            "success": conversion_result.get("success"),
            "output_path": conversion_result.get("output_path"),
            "stats": conversion_result.get("stats"),
            "message": conversion_result.get("message", "转换完成"),
            "was_already_converted": conversion_result.get("was_already_converted", False)
        }
        
        return {
            "success": True,
            "status": "completed",
            "message": f"数据文件 {file_name_clean} 异常检测完成",
            "conversion": conversion_result_optimized,
            "detection": detection_result
        }
        
    except Exception as e:
        import traceback
        return {
            "success": False,
            "error": f"智能检测失败: {str(e)}\n{traceback.format_exc()}",
            "conversion": None,
            "detection": None,
            "status": "exception"
        }

