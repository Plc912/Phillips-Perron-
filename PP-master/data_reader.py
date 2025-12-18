"""
数据读取工具
负责列出和管理data文件夹中的数据文件
"""
from pathlib import Path
from typing import Dict, Any

# 全局路径定义
PROJECT_ROOT = Path(__file__).parent.absolute()
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"

# 确保目录存在
DATA_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)


def list_data_files() -> Dict[str, Any]:
    """
    列出data文件夹中的文件及其转换状态
    
    Returns:
        文件列表和转换状态
    """
    try:
        data_files = []
        
        if not DATA_DIR.exists():
            return {
                "success": True,
                "data_dir": str(DATA_DIR),
                "message": f"data文件夹不存在: {DATA_DIR}",
                "files": []
            }
        
        # 支持的格式
        supported_extensions = ['.csv', '.txt', '.json']
        
        for file_path in sorted(DATA_DIR.iterdir()):
            if file_path.is_file() and file_path.suffix.lower() in supported_extensions:
                file_name = file_path.name
                # 检查是否已转换
                converted_file = MODELS_DIR / f"{file_path.stem}_converted.csv"
                is_converted = converted_file.exists()
                
                data_files.append({
                    "name": file_name,
                    "path": str(file_path),
                    "size": file_path.stat().st_size,
                    "is_converted": is_converted,
                    "converted_path": str(converted_file) if is_converted else None
                })
        
        return {
            "success": True,
            "data_dir": str(DATA_DIR),
            "models_dir": str(MODELS_DIR),
            "files": data_files,
            "count": len(data_files)
        }
        
    except Exception as e:
        import traceback
        return {
            "success": False,
            "error": f"列出文件失败: {str(e)}\n{traceback.format_exc()}",
            "files": []
        }

