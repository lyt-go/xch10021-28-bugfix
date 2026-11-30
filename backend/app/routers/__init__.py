"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import nutrient_report, resource

# 固定路径的营养盐周期/复核接口在前，通用 /api/{module} 资源路由在后。
ROUTERS = [nutrient_report, resource]
