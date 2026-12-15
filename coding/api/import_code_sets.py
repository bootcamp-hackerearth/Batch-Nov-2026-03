from coding.api import create_app
from coding.api.services.code_set_importer import import_code_sets


app = create_app()

if __name__ == "__main__":
    with app.app_context():
        import_code_sets()