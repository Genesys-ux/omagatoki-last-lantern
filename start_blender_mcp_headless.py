import addon_utils
import bpy

addon_utils.enable("blender_mcp", default_set=False, persistent=False)
import blender_mcp

server = blender_mcp.BlenderMCPServer(host="localhost", port=9876)
bpy.types.blendermcp_server = server
if bpy.context.scene is not None:
    bpy.context.scene.blendermcp_server_running = True
    bpy.context.scene.blendermcp_use_polyhaven = True
server.serve_forever_headless(poll_interval=0.05)
