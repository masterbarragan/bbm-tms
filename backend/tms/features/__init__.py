"""One package per feature. Adding a package here is all it takes to add a feature.

These modules are picked up by name (see tms/core/registry.py), each optional:
  models.py  SQLAlchemy models
  routes.py  `router`, an APIRouter mounted under /api/v1
  mcp.py     `register(server)`, which adds tools and resources to the MCP server
"""
