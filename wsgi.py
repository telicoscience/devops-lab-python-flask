import os

from application import create_app


# Vercel discovers WSGI entry points by scanning module-level assignments.
config = "config.ProdConfig"
if os.getenv("VERCEL_ENV") == "preview":
    config = "config.PreviewConfig"
app = create_app(config)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
