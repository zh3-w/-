"""mitmproxy 抓包演示脚本
运行: mitmdump -s mitm_demo.py
"""

from mitmproxy import http


def request(flow: http.HTTPFlow):
    """每抓到一次请求，就打印它的信息"""
    url = flow.request.pretty_url
    method = flow.request.method

    # 只显示 API 类请求，过滤掉图片/css/js 等静态资源
    if any(skip in url for skip in ['.js', '.css', '.png', '.jpg', '.gif', '.ico']):
        return

    print(f"\n>>> {method} {url}")
    if flow.request.headers.get("Content-Type"):
        print(f"    Content-Type: {flow.request.headers['Content-Type']}")

    # 如果是 POST 请求，显示请求体
    if method == "POST" and flow.request.text:
        print(f"    Body: {flow.request.text[:500]}")


def response(flow: http.HTTPFlow):
    """每收到一次响应，打印状态码和数据大小"""
    url = flow.request.pretty_url
    if any(skip in url for skip in ['.js', '.css', '.png', '.jpg', '.gif', '.ico']):
        return

    status = flow.response.status_code
    size = len(flow.response.content)
    print(f"<<< {status} {url} ({size} bytes)")
    # 如果是 JSON 响应，打印前 500 字符
    content_type = flow.response.headers.get("Content-Type", "")
    if "json" in content_type and flow.response.text:
        print(f"    Data: {flow.response.text[:500]}")
