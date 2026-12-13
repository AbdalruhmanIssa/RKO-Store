from django.apps import AppConfig


# No models: this app only reads uploaded files and returns their text.
class DocumentsConfig(AppConfig):
    name = 'documents'
