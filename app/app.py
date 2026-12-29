if __package__:
    from .api import app, run
else:
    from api import app, run

application = app


if __name__ == "__main__":
    run()
