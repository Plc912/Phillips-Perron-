"""
改进的数据预处理器
借鉴DeepLog项目的设计思想，提供更智能的列检测和数据转换功能
"""
import csv
import json
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import pandas as pd
import numpy as np

# 全局路径定义
PROJECT_ROOT = Path(__file__).parent.absolute()
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"

# 确保目录存在
DATA_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)


# 列名候选列表（按优先级排序）
TIMESTAMP_CANDIDATES = [
    "timestamp", "Timestamp", "TIMESTAMP",
    "time", "Time", "TIME",
    "datetime", "DateTime", "DATETIME",
    "date", "Date", "DATE",
    "logtime", "LogTime", "log_time",
    "created_at", "created", "event_time",
]

VALUE_CANDIDATES = [
    "value", "Value", "VALUE",
    "pid", "Pid", "PID",
    "process_id", "ProcessId",
    "node", "Node",
    "metric", "Metric",
    "count", "Count",
    "duration", "Duration",
    "response_time", "ResponseTime",
]

# 需要排除的列名（不适合作为value列）
EXCLUDE_VALUE_COLUMNS = [
    "lineid", "LineId", "line_id", "id", "Id", "ID",
    "index", "Index", "INDEX",
    "level", "Level", "LEVEL",
    "component", "Component",
    "content", "Content",
    "message", "Message",
    "eventid", "EventId", "event_id",
    "template", "Template",
    "label", "Label",
]


class DataPreprocessor:
    """
    数据预处理器类
    提供智能的列检测、数据转换和验证功能
    """
    
    def __init__(self, verbose: bool = False):
        """
        初始化预处理器
        
        Args:
            verbose: 是否打印详细信息
        """
        self.verbose = verbose
        self.stats = {}
    
    def log(self, message: str):
        """打印日志信息"""
        if self.verbose:
            print(f"[DataPreprocessor] {message}")
    
    def find_column(self, df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
        """
        在DataFrame中查找列名
        
        Args:
            df: DataFrame对象
            candidates: 候选列名列表
        
        Returns:
            找到的列名，如果未找到返回None
        """
        # 创建列名的小写映射
        lowered = {col.lower(): col for col in df.columns}
        
        # 按优先级查找
        for candidate in candidates:
            # 精确匹配
            if candidate in df.columns:
                return candidate
            # 不区分大小写匹配
            if candidate.lower() in lowered:
                return lowered[candidate.lower()]
            # 包含匹配
            for col in df.columns:
                if candidate.lower() in col.lower():
                    return col
        
        return None
    
    def find_timestamp_columns(self, df: pd.DataFrame) -> Tuple[Optional[str], Optional[List[str]]]:
        """
        查找时间戳列
        
        Returns:
            (单个时间列, 或者时间列列表)
        """
        # 优先尝试查找Date和Time列的组合（HDFS格式）
        # 因为HDFS格式的Time列单独使用会丢失日期信息
        date_col = None
        time_col_only = None
        
        for col in df.columns:
            col_lower = col.lower()
            # 查找Date列（不包含timestamp或datetime）
            if col_lower in ['date', 'day'] and 'time' not in col_lower:
                date_col = col
            # 查找Time列（不包含timestamp或datetime）
            elif col_lower == 'time' and 'date' not in col_lower:
                time_col_only = col
        
        if date_col and time_col_only:
            self.log(f"找到时间列组合: {date_col} + {time_col_only}")
            return None, [date_col, time_col_only]
        
        # 如果没有找到组合，尝试查找单个时间列
        time_col = self.find_column(df, TIMESTAMP_CANDIDATES)
        if time_col:
            self.log(f"找到单个时间列: {time_col}")
            return time_col, None
        
        return None, None
    
    def find_value_column(self, df: pd.DataFrame, exclude_cols: List[str] = None) -> Optional[str]:
        """
        查找数值列
        
        Args:
            df: DataFrame对象
            exclude_cols: 要排除的列名列表
        
        Returns:
            找到的列名，如果未找到返回None
        """
        if exclude_cols is None:
            exclude_cols = []
        
        # 首先尝试从候选列表查找
        value_col = self.find_column(df, VALUE_CANDIDATES)
        if value_col and value_col not in exclude_cols:
            # 检查是否为数值类型
            if pd.api.types.is_numeric_dtype(df[value_col]):
                return value_col
        
        # 如果没找到，查找所有数值列，排除不适合的列
        for col in df.columns:
            # 跳过已排除的列
            if col in exclude_cols:
                continue
            
            # 跳过明确要排除的列
            if any(excl.lower() in col.lower() for excl in EXCLUDE_VALUE_COLUMNS):
                continue
            
            # 检查是否为数值类型
            if pd.api.types.is_numeric_dtype(df[col]):
                # 检查是否为严格递增序列（可能是ID列）
                if self.is_strictly_increasing(df[col]):
                    self.log(f"跳过严格递增列: {col}（可能是ID列）")
                    continue
                
                self.log(f"找到数值列: {col}")
                return col
        
        return None
    
    def is_strictly_increasing(self, series: pd.Series, tolerance: float = 1.0) -> bool:
        """
        检查序列是否为严格递增（可能是ID列）
        
        Args:
            series: pandas Series
            tolerance: 增量容差（默认1.0）
        
        Returns:
            是否为严格递增
        """
        if len(series) < 2:
            return False
        
        # 计算差分
        diffs = series.diff()[1:]
        
        # 检查是否都接近tolerance（考虑浮点数误差）
        is_constant_diff = np.allclose(diffs, tolerance, rtol=0.1)
        
        # 检查是否从1或0开始
        starts_from_zero_or_one = series.iloc[0] in [0, 1, 0.0, 1.0]
        
        return is_constant_diff and starts_from_zero_or_one
    
    def parse_timestamp(self, value: Any, date_value: Any = None) -> Optional[str]:
        """
        解析时间戳为ISO8601格式字符串
        
        Args:
            value: 时间戳值（可以是字符串、数字等）
            date_value: 日期值（用于HDFS格式的Date + Time组合）
        
        Returns:
            ISO8601格式的时间字符串，解析失败返回None
        """
        try:
            # 如果有date_value，说明是HDFS格式（YYMMDD + HHMMSS）
            if date_value is not None:
                # 转换为整数字符串（去掉小数点）
                date_str = str(int(float(date_value))).strip()
                time_str = str(int(float(value))).strip()
                
                # 确保格式正确（可能需要补零）
                date_str = date_str.zfill(6)  # 补齐到6位
                time_str = time_str.zfill(6)  # 补齐到6位
                
                # 解析YYMMDD格式
                if len(date_str) == 6:
                    year = 2000 + int(date_str[:2])
                    month = int(date_str[2:4])
                    day = int(date_str[4:6])
                else:
                    self.log(f"日期格式错误: {date_str} (需要6位YYMMDD)")
                    return None
                
                # 解析HHMMSS格式
                if len(time_str) == 6:
                    hour = int(time_str[:2])
                    minute = int(time_str[2:4])
                    second = int(time_str[4:6])
                else:
                    self.log(f"时间格式错误: {time_str} (需要6位HHMMSS)")
                    return None
                
                dt = datetime(year, month, day, hour, minute, second)
                return dt.isoformat()
            
            # 如果是数字，尝试作为UNIX时间戳解析
            if isinstance(value, (int, float)) or (isinstance(value, str) and value.replace('.', '').isdigit()):
                timestamp = float(value)
                
                # 判断是秒还是毫秒
                if timestamp > 1e10:  # 毫秒级时间戳
                    timestamp = timestamp / 1000
                
                dt = datetime.fromtimestamp(timestamp)
                return dt.isoformat()
            
            # 尝试作为字符串解析
            if isinstance(value, str):
                # 尝试pandas的to_datetime
                dt = pd.to_datetime(value, errors='coerce')
                if pd.notna(dt):
                    return dt.isoformat()
            
            return None
            
        except Exception as e:
            self.log(f"解析时间戳失败: value={value}, date_value={date_value}, 错误: {e}")
            return None
    
    def convert_csv(
        self,
        input_path: Path,
        output_path: Path,
        time_column: Optional[str] = None,
        value_column: Optional[str] = None,
        nrows: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        转换CSV文件
        
        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            time_column: 指定时间列（可选）
            value_column: 指定数值列（可选）
            nrows: 读取行数限制（可选）
        
        Returns:
            转换结果字典
        """
        try:
            # 读取CSV文件
            self.log(f"读取CSV文件: {input_path}")
            df = pd.read_csv(input_path, nrows=nrows)
            total_rows = len(df)
            self.log(f"总行数: {total_rows}")
            
            # 识别列
            if time_column is None:
                time_col, time_cols = self.find_timestamp_columns(df)
            else:
                time_col = time_column
                time_cols = None
            
            if value_column is None:
                exclude_cols = [time_col] if time_col else (time_cols if time_cols else [])
                value_col = self.find_value_column(df, exclude_cols=exclude_cols)
            else:
                value_col = value_column
            
            # 验证列是否找到
            if time_col is None and time_cols is None:
                return {
                    "success": False,
                    "error": "无法识别时间列，请手动指定time_column参数",
                    "available_columns": list(df.columns),
                    "data": [],
                    "output_path": None,
                    "stats": {}
                }
            
            if value_col is None:
                return {
                    "success": False,
                    "error": "无法识别数值列，请手动指定value_column参数",
                    "available_columns": list(df.columns),
                    "data": [],
                    "output_path": None,
                    "stats": {}
                }
            
            self.log(f"使用时间列: {time_col or time_cols}")
            self.log(f"使用数值列: {value_col}")
            
            # 转换数据
            converted_data = []
            invalid_rows = 0
            
            for idx, row in df.iterrows():
                try:
                    # 解析时间
                    if time_col:
                        time_str = self.parse_timestamp(row[time_col])
                    else:
                        # 组合Date和Time列
                        time_str = self.parse_timestamp(row[time_cols[1]], row[time_cols[0]])
                    
                    if time_str is None:
                        invalid_rows += 1
                        continue
                    
                    # 解析数值
                    value = float(row[value_col])
                    if pd.isna(value):
                        invalid_rows += 1
                        continue
                    
                    converted_data.append({
                        "time": time_str,
                        "value": value
                    })
                    
                except Exception as e:
                    invalid_rows += 1
                    continue
            
            # 按时间排序
            converted_data.sort(key=lambda x: x['time'])
            
            # 检查是否为严格递增序列
            is_strictly_increasing = False
            if len(converted_data) > 1:
                values = [item['value'] for item in converted_data]
                diffs = [values[i+1] - values[i] for i in range(len(values)-1)]
                if all(abs(diff - 1.0) < 0.01 for diff in diffs) and abs(values[0] - 1.0) < 0.01:
                    is_strictly_increasing = True
            
            # 保存到CSV文件
            if converted_data:
                with open(output_path, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=['time', 'value'])
                    writer.writeheader()
                    writer.writerows(converted_data)
                
                self.log(f"成功保存到: {output_path}")
            
            # 构建返回结果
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
                    "invalid_rows": invalid_rows,
                    "time_column": time_col or str(time_cols),
                    "value_column": value_col
                }
            }
            
            # 如果检测到严格递增序列，添加警告
            if is_strictly_increasing:
                result["warning"] = (
                    "检测到value列可能是严格递增的ID列（如LineId），"
                    "这会导致PP检验将所有点标记为异常。"
                    "建议使用其他数值列（如Pid）作为value列。"
                )
                self.log("警告: " + result["warning"])
            
            return result
            
        except Exception as e:
            import traceback
            return {
                "success": False,
                "error": f"CSV转换失败: {str(e)}",
                "traceback": traceback.format_exc(),
                "data": [],
                "output_path": None,
                "stats": {}
            }
    
    def convert(
        self,
        input_file: str,
        output_file: Optional[str] = None,
        time_column: Optional[str] = None,
        value_column: Optional[str] = None,
        nrows: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        转换数据文件为统一的时间序列格式
        
        Args:
            input_file: 输入文件路径
            output_file: 输出文件路径（可选）
            time_column: 指定时间列（可选）
            value_column: 指定数值列（可选）
            nrows: 读取行数限制（可选）
        
        Returns:
            转换结果字典
        """
        # 解析输入路径
        input_path = Path(input_file)
        if not input_path.is_absolute():
            input_path = PROJECT_ROOT / input_path
        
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
            output_path = Path(output_file)
            if not output_path.is_absolute():
                output_path = PROJECT_ROOT / output_path
        else:
            output_path = MODELS_DIR / f"{input_path.stem}_converted.csv"
        
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 根据文件扩展名选择转换方法
        file_ext = input_path.suffix.lower()
        
        if file_ext == '.csv':
            return self.convert_csv(
                input_path, output_path,
                time_column=time_column,
                value_column=value_column,
                nrows=nrows
            )
        elif file_ext in ['.txt', '.log']:
            # TXT文件可以尝试作为CSV读取
            return self.convert_csv(
                input_path, output_path,
                time_column=time_column,
                value_column=value_column,
                nrows=nrows
            )
        else:
            return {
                "success": False,
                "error": f"不支持的文件格式: {file_ext}",
                "supported_formats": [".csv", ".txt", ".log"],
                "data": [],
                "output_path": None,
                "stats": {}
            }


def resolve_path(file_path: str) -> Path:
    """解析文件路径"""
    path = Path(file_path)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


if __name__ == "__main__":
    # 测试代码
    preprocessor = DataPreprocessor(verbose=True)
    
    # 测试转换HDFS数据
    result = preprocessor.convert("data/HDFS_2k.log_structured.csv")
    print("\n转换结果:")
    print(f"成功: {result['success']}")
    print(f"统计: {result.get('stats', {})}")
    if result.get('warning'):
        print(f"警告: {result['warning']}")

