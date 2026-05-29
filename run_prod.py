# run_prod.py - Flask生产启动文件
# 已自动配置HTTPS代理和花生壳域名
from app import app  # 假设你的Flask应用实例在app.py中叫app
from waitress import serve

# 告诉Flask信任来自Nginx的代理头（HTTPS必须）
app.config['TRUSTED_PROXIES'] = ['127.0.0.1']
app.config['PREFERRED_URL_SCHEME'] = 'https'  # 强制所有生成的URL使用HTTPS

if __name__ == '__main__':
    print("Waitress生产服务器启动成功")
    print("本地直接访问：http://127.0.0.1:5000")
    print("通过Nginx访问：http://localhost")
    print("公网访问地址：https://124ig96ct9071.vicp.fun")
    print("按 Ctrl+C 停止服务")
    
    # 只监听本地回环地址，不直接暴露给公网
    serve(app, host='127.0.0.1', port=5000, threads=8)