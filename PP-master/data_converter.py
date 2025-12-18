"""
数据转换工具
负责将原始数据文件转换为统一的时间序列格式
"""
import csv
import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import pandas as pd
import numpy as np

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
    加载并转换数据文件为统一的时间序列格式
    
    Args:
        input_file: 输入文件路径（相对于项目根目录或绝对路径）
        output_file: 输出文件路径（可选，默认保存到models文件夹）
        format_opts: 格式选项，包含列名映射等
    
    Returns:
        转换结果字典，包含：
        - success: 是否成功
        - data: 转换后的数据列表 list[dict{"time": str, "value": float}]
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
                # 优先查找包含timestamp的列
                for keyword in ['Timestamp', 'timestamp']:
                    for col in df.columns:
                        if keyword in col:
                            time_col = col
                            break
                    if time_col:
                        break
                # 如果没有找到，优先查找Date列（因为可能需要与Time列合并）
                if time_col is None:
                    for col in df.columns:
                        if col.lower() == 'date':
                            time_col = col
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
                    excluded_cols = ['LineId', 'Id', 'id', 'lineid', 'line_id']
                    available_cols = [col for col in numeric_cols if col not in excluded_cols]
                    
                    if len(available_cols) > 0:
                        # 优先选择有意义的数值列（如Pid、value等）
                        for preferred_col in ['Pid', 'pid', 'value', 'Value', 'count', 'Count']:
                            if preferred_col in available_cols:
                                value_col = preferred_col
                                break
                        # 如果没有找到优先列，选择第一个可用列
                        if value_col is None:
                            value_col = available_cols[0]
                    else:
                        # 如果所有数值列都被排除了，使用第一个（但给出警告）
                        value_col = numeric_cols[0]
            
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
            # 如果找到的是Time列，也尝试查找Date列
            elif time_col and time_col.lower() == 'time':
                time_only_col = time_col
                # 查找Date列
                for col in df.columns:
                    if col.lower() == 'date' and col != time_col:
                        date_col = col
                        break
            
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
                            # 尝试多种时间格式
                            for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%Y/%m/%d %H:%M:%S', 
                                       '%Y/%m/%d', '%Y-%m-%d-%H.%M.%S.%f']:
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
        
        # 保存到CSV文件
        if converted_data:
            with open(output_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=['time', 'value'])
                writer.writeheader()
                writer.writerows(converted_data)
        
        # 不返回数据，只返回统计信息，完整数据已保存到文件
        # 客户端可以根据需要读取文件
        
        return {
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
        
    except Exception as e:
        return {
            "success": False,
            "error": f"数据转换失败: {str(e)}",
            "data": [],
            "output_path": None,
            "stats": {"total_rows": total_rows, "invalid_rows": invalid_rows}
        }


def convert_data_to_timeseries(
    input_file: str,
    output_file: Optional[str] = None,
    format_opts: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    数据转换工具（load_and_convert_data的别名）
    
    Args:
        input_file: 输入文件路径
        output_file: 输出文件路径（可选）
        format_opts: 格式选项（可选）
    
    Returns:
        转换结果字典
    """
    return load_and_convert_data(input_file, output_file, format_opts)


def auto_convert_data(file_name: Optional[str] = None) -> Dict[str, Any]:
    """
    自动转换数据文件
    
    Args:
        file_name: 要转换的文件名（可选，如果不提供则转换所有未转换的文件）
    
    Returns:
        转换结果
    """
    try:
        # 导入list_data_files以避免循环导入
        from data_reader import list_data_files
        
        if file_name:
            # 转换指定文件
            input_path = DATA_DIR / file_name
            if not input_path.exists():
                return {
                    "success": False,
                    "error": f"文件不存在: {file_name}",
                    "converted_files": []
                }
            
            result = load_and_convert_data(str(input_path))
            return {
                "success": result["success"],
                "converted_files": [result] if result["success"] else [],
                "error": result.get("error")
            }
        else:
            # 转换所有未转换的文件
            files_info = list_data_files()
            if not files_info["success"]:
                return files_info
            
            converted_files = []
            for file_info in files_info["files"]:
                if not file_info["is_converted"]:
                    result = load_and_convert_data(file_info["path"])
                    if result["success"]:
                        converted_files.append(result)
            
            return {
                "success": True,
                "converted_files": converted_files,
                "count": len(converted_files)
            }
            
    except Exception as e:
        return {
            "success": False,
            "error": f"自动转换失败: {str(e)}",
            "converted_files": []
        }

