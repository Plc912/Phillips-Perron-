# PP检验工具:Phillips-Perron平稳性检验

作者：庞力铖

邮箱：3522236586@qq.com

GitHub:

## 项目简介

这是一个基于MCP协议的时间序列平稳性检验工具，使用Phillips-Perron检验方法进行异常检测，弥补ADF检验对异方差的敏感性。本项目实现了Phillips-Perron（PP）单位根检验，用于判断时间序列的平稳性。PP检验是ADF检验的改进版本，对异方差和自相关更加稳健，适用于时间序列异常检测场景。

## 功能特性

- **多格式数据支持**：支持CSV、TXT、JSON格式的数据文件
- **自动数据转换**：自动识别时间列和数值列，统一转换为标准时间序列格式
- **PP平稳性检验**：使用Phillips-Perron方法进行单位根检验
- **滑动窗口检测**：支持滑动窗口方式进行异常检测
- **智能转换**：自动检测已转换文件，避免重复转换

## 安装依赖

确保Python版本为3.11.13，然后安装依赖：

```bash
pip install -r requirements.txt
```

## 启动方法

启动MCP服务器：

```bash
python mcp_server.py
```

服务器将在 `127.0.0.1:2701` 启动，使用SSE传输协议。

## 工具说明

### 1. detect_with_auto_convert（智能检测工具，推荐使用）

**✨ 新增智能检测流程：**

1. 先检查 `models/` 文件夹是否已有 `xxxx_converted.csv` 格式的转换文件
2. 如果没有，从 `data/` 文件夹读取原文件并自动转换格式到 `models/` 文件夹
3. 转换成功后，如果 `auto_detect=False`，返回提示询问是否继续检测
4. 如果 `auto_detect=True`（默认），自动进行异常检测

**参数：**

- `file_name` (str, 必需): 数据文件名（data文件夹中的文件名）
- `regression` (str, 可选): 回归类型，可选值：'c'（常数项，默认）、'ct'（常数项+趋势）、'nc'（无常数项）
- `autolag` (str, 可选): 滞后阶数选择方法，可选值：'AIC'（默认）、'BIC'、't-stat'
- `window_size` (int, 可选): 滑动窗口大小，默认50
- `threshold` (float, 可选): 异常检测阈值（p值阈值），默认0.05
- `auto_detect` (bool, 可选): 是否自动进行检测，默认True。如果为False，转换后会询问是否继续

**返回（成功情况）：**

```json
{
  "success": true,
  "status": "completed",  // 或 "conversion_completed_awaiting_confirmation"（当auto_detect=False时）
  "message": "数据文件 xxx.csv 异常检测完成",
  "conversion": {
    "success": true,
    "output_path": "models/xxx_converted.csv",
    "was_already_converted": false,  // true表示使用已有文件，false表示刚转换
    "stats": {
      "total_rows": 1000,
      "valid_rows": 950,
      "invalid_rows": 50
    }
  },
  "detection": {
    "success": true,
    "anomaly_indices": [49, 50, 51, 98, 99, 100, ...],  // 只返回异常点的行号列表（从0开始）
    "anomaly_summary": {
      "total_anomalies": 200,
      "anomaly_rate": 21.05,
      "note": "anomaly_indices包含所有异常点的行号，可根据行号查看转换后文件中的完整数据"
    },
    "test_results": {
      "total_windows": 900,
      "successful_tests": 900,
      "stationary_windows": 100,
      "non_stationary_windows": 800,
      "min_pvalue": 0.01,
      "max_pvalue": 0.95,
      "avg_pvalue": 0.15,
      "sample_test_result": {...}
    },
    "total_points": 950,
    "anomaly_count": 200,
    "window_size": 50
  }
}
```

**返回（转换后等待确认，auto_detect=False时）：**

```json
{
  "success": true,
  "status": "conversion_completed_awaiting_confirmation",
  "message": "数据文件 xxx.csv 已成功转换为标准时间序列格式！",
  "prompt": "文件 xxx.csv 已经转换了相应格式，是否开始检测其异常值并返回给您检测结果和有效建议？",
  "conversion": {...},
  "detection": null,
  "next_action": {
    "description": "如需继续检测，请再次调用此工具",
    "parameters": {...}
  }
}
```

**返回（失败情况）：**

```json
{
  "success": false,
  "status": "conversion_failed_no_valid_data",  // 或其他错误状态
  "error": "数据转换失败: 所有 2000 行数据都无法解析",
  "suggestion": "请尝试使用新的 data_preprocessor 模块，或手动指定 time_column 和 value_column 参数",
  "conversion": {...},
  "detection": null
}
```

**注意：** 为了控制返回数据大小，避免token超限，工具会：

- **只返回异常点的行号列表**（`anomaly_indices`），不返回完整异常点信息
  - 客户端可以根据行号去查看转换后文件中的完整数据
  - 行号从0开始，对应转换后CSV文件的行号（不包括表头）
- **不返回转换后的数据**（完整数据已保存到 `output_path`指定的文件）
- 测试结果只返回统计信息和简化的示例结果，不返回所有窗口的详细结果

**数据列识别说明：**

- 时间列：自动识别Date、Time、Timestamp等列，支持Date和Time列合并（如HDFS格式）
- 数值列：自动排除LineId、Id等递增ID列，优先选择Pid、value等有意义的数值列
- 如果自动识别不正确，可以通过 `time_column`和 `value_column`参数手动指定

### 2. detect_pp_anomaly（主检测工具）

对已转换的数据文件进行PP异常检测。

**参数：**

- `file_path` (str, 必需): 数据文件路径（models文件夹中的转换后文件）
- `regression` (str, 可选): 回归类型，默认'c'
- `autolag` (str, 可选): 滞后阶数选择方法，默认'AIC'
- `window_size` (int, 可选): 滑动窗口大小，默认50
- `threshold` (float, 可选): 异常检测阈值，默认0.05

**返回：**

```json
{
  "success": true,
  "anomalies": [...],
  "test_results": {
    "success": true,
    "statistic": -2.34,
    "pvalue": 0.15,
    "critical_values": {
      "1%": -3.43,
      "5%": -2.86,
      "10%": -2.57
    },
    "is_stationary": true,
    "rho": 0.98,
    "regression": "c"
  },
  "total_points": 950,
  "anomaly_count": 5
}
```

### 3. convert_data_to_timeseries（数据转换工具）

将原始数据文件转换为统一的时间序列格式。

**参数：**

- `input_file` (str, 必需): 输入文件路径（data文件夹中的文件）
- `output_file` (str, 可选): 输出文件路径（默认保存到models文件夹）
- `time_column` (str, 可选): 时间列名（如果不提供则自动识别）
- `value_column` (str, 可选): 数值列名（如果不提供则自动识别）

**返回：**

```json
{
  "success": true,
  "data": [
    {"time": "2023-01-01T12:00:00", "value": 10.5},
    {"time": "2023-01-01T13:00:00", "value": 11.2}
  ],
  "output_path": "models/xxx_converted.csv",
  "stats": {
    "total_rows": 1000,
    "valid_rows": 950,
    "invalid_rows": 50
  }
}
```

### 4. list_data_files（列出数据文件）

列出data文件夹中的所有文件及其转换状态。

**参数：** 无

**返回：**

```json
{
  "success": true,
  "data_dir": "E:/path/to/data",
  "files": [
    {
      "name": "data.csv",
      "path": "E:/path/to/data/data.csv",
      "size": 102400,
      "is_converted": true,
      "converted_path": "E:/path/to/models/data_converted.csv"
    }
  ]
}
```

### 5. auto_convert_data（自动转换工具）

自动转换data文件夹中的数据文件。

**参数：**

- `file_name` (str, 可选): 要转换的文件名（如果不提供则转换所有未转换的文件）

**返回：**

```json
{
  "success": true,
  "converted_files": [...],
  "count": 3
}
```

## 输入输出格式

### 输入数据格式

支持以下格式的原始数据文件：

1. **CSV格式**：包含时间列和数值列
2. **TXT格式**：制表符或逗号分隔的文本文件
3. **JSON格式**：包含时间戳和数值的JSON数组

**时间列识别规则：**

- 自动识别包含关键词的列：time, date, timestamp, Time, Date, Timestamp
- 支持ISO8601格式字符串
- 支持UNIX时间戳（秒或毫秒）

**数值列识别规则：**

- 自动识别数值类型的列

### 输出数据格式

转换后的数据保存为CSV格式，包含两列：

- `time`：ISO8601格式的时间字符串
- `value`：浮点数值

## 算法参数说明

### regression参数

- `'c'`：包含常数项的回归（默认）
- `'ct'`：包含常数项和趋势项的回归
- `'nc'`：不包含常数项的回归

### autolag参数

- `'AIC'`：使用Akaike信息准则选择滞后阶数（默认）
- `'BIC'`：使用Bayesian信息准则选择滞后阶数
- `'t-stat'`：使用t统计量选择滞后阶数

### window_size参数

滑动窗口的大小，用于对长序列进行分段检验。窗口越大，检验结果越稳定，但计算量也越大。

### threshold参数

p值阈值，用于判断异常点。在新的检测策略中，threshold主要用于：

- 判断p值是否显著（在策略1和策略2中使用）
- 作为p值下降检测的参考基准

**注意**：新的异常检测策略不再仅仅因为"非平稳"就标记为异常，而是检测"平稳性突然变化"：

- 策略1：检测平稳性状态的突然改变（从平稳变为非平稳）
- 策略2：检测p值的突然大幅下降（超过30%，且前一个p值相对较大）
- 策略3：检测统计量的突然变化（超过2.0）

## 注意事项

1. **数据文件位置**：数据文件应放置在 `data/` 文件夹中
2. **文件命名**：调用工具时，`file_name` 参数只需提供文件名（如 "HDFS_2k.log_structured.csv"），不需要完整路径
3. **自动转换**：转换后的文件会自动保存到 `models/` 文件夹，文件名格式为 `原文件名_converted.csv`
4. **数据长度**：时间序列数据长度建议至少50个点，以获得可靠的检验结果
5. **无效数据**：无效数据行（无法解析的时间或数值）会自动丢弃，并在统计信息中记录
6. **时间格式**：
   - 支持ISO8601格式字符串
   - 支持UNIX时间戳（秒或毫秒）
   - 对于HDFS格式文件，自动识别并合并Date和Time列（YYMMDD和HHMMSS格式）
7. **服务器地址**：服务器默认监听本地地址 `127.0.0.1:2701`，如需修改请编辑 `mcp_server.py` 中的 `main()` 函数

## 文件路径说明

- **data文件夹**：存放原始数据文件（CSV、TXT、JSON格式）
- **models文件夹**：存放转换后的标准化时间序列数据（CSV格式，包含time和value两列）
- **相对路径**：工具支持相对路径和绝对路径，相对路径会相对于项目根目录解析
- **文件查找**：如果指定文件不存在，工具会返回详细的错误信息，包括可用文件列表

## 技术说明

PP检验（Phillips-Perron检验）是对ADF检验的改进，主要优势在于：

1. **对异方差更稳健**：使用Newey-West调整来处理异方差和自相关
2. **无需选择滞后阶数**：不依赖于滞后阶数的选择
3. **适用于多种时间序列**：对不同类型的非平稳序列都有良好的检验效果

本实现使用滑动窗口方法对长序列进行分段检验，通过检测平稳性的突然变化来识别异常区域。

**改进的异常检测策略**（v2.0）：

- 不再仅仅检测"非平稳"，而是检测"平稳性突然变化"
- 策略1：检测平稳性状态的突然改变（从平稳变为非平稳）
- 策略2：检测p值的突然大幅下降（超过30%，且前一个p值相对较大）
- 策略3：检测统计量的突然变化（超过2.0）

这种方法更适合检测有趋势的正常时间序列数据中的异常点，避免了将整个非平稳序列都标记为异常的问题。
