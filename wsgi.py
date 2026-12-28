import os

from application import create_app


# Vercel discovers WSGI entry points by scanning module-level assignments.
development = (os.getenv("FLASK_ENV") == "development"
               and not os.getenv("VERCEL"))
config = "config.DevConfig" if development else "config.ProdConfig"
if os.getenv("VERCEL_ENV") == "preview":
    config = "config.PreviewConfig"
app = create_app(config)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
