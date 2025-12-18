"""
PP检验MCP服务器
Phillips-Perron平稳性检验工具
"""
from pathlib import Path
from fastmcp import FastMCP

# 定义项目路径
PROJECT_ROOT = Path(__file__).parent.absolute()
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"

# 确保目录存在
DATA_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)

# 创建MCP实例
mcp = FastMCP("PP检验工具")


def resolve_path(file_path: str) -> Path:
    """
    解析文件路径
    
    Args:
        file_path: 文件路径（相对或绝对路径）
    
    Returns:
        解析后的Path对象
    """
    path = Path(file_path)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


# 导入工具实现
from pp_tool import (
    detect_pp_anomaly,
    detect_with_auto_convert
)
from data_converter import (
    load_and_convert_data,
    convert_data_to_timeseries,
    auto_convert_data
)
from data_reader import (
    list_data_files
)


@mcp.tool()
def detect_with_auto_convert_tool(
    file_name: str,
    regression: str = 'c',
    autolag: str = 'AIC',
    window_size: int = 50,
    threshold: float = 0.05,
    auto_detect: bool = True
) -> dict:
    """
    智能检测工具（推荐使用）
    
    改进功能：
    1. 先检查models文件夹是否有转换后的文件（xxxx_converted.csv格式）
    2. 如果没有，从data文件夹读取原文件并自动转换格式到models文件夹
    3. 转换成功后，如果auto_detect=False，返回提示询问是否继续检测
    4. 如果auto_detect=True（默认），自动进行异常检测
    
    Args:
        file_name: 数据文件名（data文件夹中的文件名）
        regression: 回归类型，可选值：'c'（常数项，默认）、'ct'（常数项+趋势）、'nc'（无常数项）
        autolag: 滞后阶数选择方法，可选值：'AIC'（默认）、'BIC'、't-stat'
        window_size: 滑动窗口大小，默认50
        threshold: 异常检测阈值（p值阈值），默认0.05
        auto_detect: 是否自动进行检测（默认True）。如果为False，转换后会询问是否继续
    
    Returns:
        包含转换和检测结果的字典
    """
    return detect_with_auto_convert(
        file_name=file_name,
        regression=regression,
        autolag=autolag,
        window_size=window_size,
        threshold=threshold,
        auto_detect=auto_detect
    )


@mcp.tool()
def detect_pp_anomaly_tool(
    file_path: str,
    regression: str = 'c',
    autolag: str = 'AIC',
    window_size: int = 50,
    threshold: float = 0.05
) -> dict:
    """
    主检测工具：使用PP检验进行时间序列异常检测
    
    Args:
        file_path: 数据文件路径（models文件夹中的转换后文件，可以是相对路径或绝对路径）
        regression: 回归类型，可选值：'c'（常数项，默认）、'ct'（常数项+趋势）、'nc'（无常数项）
        autolag: 滞后阶数选择方法，可选值：'AIC'（默认）、'BIC'、't-stat'
        window_size: 滑动窗口大小，默认50
        threshold: 异常检测阈值（p值阈值），默认0.05
    
    Returns:
        检测结果字典，包含：
        - success: 是否成功
        - anomalies: 异常点列表
        - test_results: 检验结果
        - total_points: 总数据点数
        - anomaly_count: 异常点数量
    """
    return detect_pp_anomaly(
        file_path=file_path,
        regression=regression,
        autolag=autolag,
        window_size=window_size,
        threshold=threshold
    )


@mcp.tool()
def convert_data_to_timeseries_tool(
    input_file: str,
    output_file: str = None,
    time_column: str = None,
    value_column: str = None
) -> dict:
    """
    数据转换工具：将原始数据文件转换为统一的时间序列格式
    
    Args:
        input_file: 输入文件路径（data文件夹中的文件，可以是相对路径或绝对路径）
        output_file: 输出文件路径（可选，默认保存到models文件夹，使用输入文件名_converted.csv）
        time_column: 时间列名（可选，如果不提供则自动识别）
        value_column: 数值列名（可选，如果不提供则自动识别）
    
    Returns:
        转换结果字典，包含：
        - success: 是否成功
        - data: 转换后的数据列表
        - output_path: 输出文件路径
        - stats: 统计信息（总行数、有效行数、无效行数）
    """
    format_opts = {}
    if time_column:
        format_opts['time_column'] = time_column
    if value_column:
        format_opts['value_column'] = value_column
    
    return load_and_convert_data(
        input_file=input_file,
        output_file=output_file,
        format_opts=format_opts
    )


@mcp.tool()
def list_data_files_tool() -> dict:
    """
    列出data文件夹中的文件及其转换状态
    
    Returns:
        文件列表和转换状态字典，包含：
        - success: 是否成功
        - data_dir: data文件夹路径
        - files: 文件列表，每个文件包含：
          - name: 文件名
          - path: 文件路径
          - size: 文件大小（字节）
          - is_converted: 是否已转换
          - converted_path: 转换后的文件路径（如果已转换）
    """
    return list_data_files()


@mcp.tool()
def auto_convert_data_tool(file_name: str = None) -> dict:
    """
    自动转换工具：自动转换data文件夹中的数据文件
    
    Args:
        file_name: 要转换的文件名（可选，如果不提供则转换所有未转换的文件）
    
    Returns:
        转换结果字典，包含：
        - success: 是否成功
        - converted_files: 转换后的文件列表
        - count: 转换的文件数量
    """
    return auto_convert_data(file_name=file_name)


def main():
    """启动MCP服务器"""
    mcp.run(transport="sse", host="127.0.0.1", port=2701)


if __name__ == "__main__":
    main()

