"""WSGI / Waitress 入口。"""

from app import create_app

app = create_app()
application = app

if __name__ == "__main__":
    from waitress import serve

    serve(app, host="127.0.0.1", port=8080)
