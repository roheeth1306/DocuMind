"""Exercise document migration and upload against an isolated library."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pymupdf


def main():
    with tempfile.TemporaryDirectory() as temp:
        os.environ['DOCUMIND_DATA_DIR'] = temp
        import server
        assert server.DATA_DIR == Path(temp)
        with patch('vector_store.embed_texts', side_effect=lambda batch: np.ones((len(batch),384),dtype='float32')):
            file = server.UPLOADS_DIR/'receipt.pdf'
            with pymupdf.open() as doc, pymupdf.open() as source:
                page = source.new_page()
                page.insert_text((60,120), "Invoice number 73516",fontsize=30)
                doc.new_page().insert_image(page.rect,stream=page.get_pixmap(dpi=180).tobytes())
                doc.save(file)
            size = file.stat().st_size
            job = server._new_job(file.name,size)
            server._process_upload(job,file,file.name,size)
            assert server._get_job(job)['status']=='done',server._get_job(job)
            assert any('73516' in c['text'] for c in server._chunks)
            doc = next(iter(server._docs.values()))
            assert doc.pop('parser_version')==server.PARSER_VERSION
            server._save_manifest_locked()
            with patch.object(server,'extract_pages',wraps=server.extract_pages) as extract:
                server.initialize()
                server.initialize()
                assert extract.call_count==1
                assert next(iter(server._docs.values()))['parser_version']==server.PARSER_VERSION
                assert any('73516' in c['text'] for c in server._chunks)
            print('Scanned upload, one-time migration and reload passed')


if __name__=='__main__':
    main()
