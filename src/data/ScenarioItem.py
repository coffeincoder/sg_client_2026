class ScenarioItem:
    def __init__(self, zone, file, file_esp_filename=None, line_files=None, **kwargs):
        self.zone = zone
        self.file = file
        self.file_esp_filename = file_esp_filename
        self.line_files = line_files or {}

