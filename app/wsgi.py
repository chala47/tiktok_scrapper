if __package__:
    from .app import app
else:
    from app import app

application = app
