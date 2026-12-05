"""Google Document AI (Form Parser processor).

Form Parser reads printed and handwritten text, detects tables cell by cell and returns key/value
pairs with a confidence score for each, which is what a paper register needs.
"""

from ...config import get_settings
from .base import OcrCell, OcrResult, OcrTable


class GoogleDocumentAI:
    name = "google"

    def __init__(self):
        from google.api_core.client_options import ClientOptions
        from google.cloud import documentai

        s = get_settings()
        if not (s.google_project_id and s.google_processor_id):
            raise RuntimeError("Set GOOGLE_PROJECT_ID and GOOGLE_PROCESSOR_ID to use Document AI")
        credentials = None
        if s.google_application_credentials:
            from google.oauth2 import service_account

            credentials = service_account.Credentials.from_service_account_file(s.google_application_credentials)
        self._documentai = documentai
        self.client = documentai.DocumentProcessorServiceClient(
            credentials=credentials,
            client_options=ClientOptions(api_endpoint=f"{s.google_location}-documentai.googleapis.com"),
        )
        self.processor = self.client.processor_path(s.google_project_id, s.google_location, s.google_processor_id)

    def extract(self, image_jpeg: bytes, template: dict) -> OcrResult:
        dai = self._documentai
        request = dai.ProcessRequest(
            name=self.processor,
            raw_document=dai.RawDocument(content=image_jpeg, mime_type="image/jpeg"),
        )
        doc = self.client.process_document(request=request).document
        text = doc.text

        def anchor_text(layout) -> str:
            return "".join(
                text[int(seg.start_index or 0) : int(seg.end_index)] for seg in layout.text_anchor.text_segments
            ).strip()

        def rows_of(rows) -> list[list[OcrCell]]:
            out = []
            for row in rows:
                cells: list[OcrCell] = []
                for cell in row.cells:
                    cells.append(OcrCell(anchor_text(cell.layout), float(cell.layout.confidence or 0.0)))
                    # keep column positions aligned when a cell spans several columns
                    cells.extend(OcrCell("", 0.0) for _ in range(max(int(cell.col_span or 1), 1) - 1))
                out.append(cells)
            return out

        result = OcrResult(provider=self.name, text=text)
        for page in doc.pages:
            for table in page.tables:
                result.tables.append(OcrTable(rows_of(table.header_rows), rows_of(table.body_rows)))
            for ff in page.form_fields:
                key = anchor_text(ff.field_name).rstrip(":").strip()
                if key:
                    result.form_fields[key] = OcrCell(anchor_text(ff.field_value), float(ff.field_value.confidence or 0))
            if page.layout.orientation:
                result.meta["orientation"] = dai.Document.Page.Layout.Orientation(page.layout.orientation).name
        return result
