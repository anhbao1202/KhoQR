"""Check the PNG encoder against the bundled mobile decoder, entirely in memory."""
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from PIL import Image
from backend.qr_utils import payload, png_data, labels_pdf


@pytest.mark.parametrize("kind,code",[("P","TEST-QR-001"),("K","K-TEST-002")])
def test_new_label_roundtrip(kind,code):
    node=shutil.which("node") or Path(sys.executable).parent.parent/"Lib/site-packages/playwright/driver/node.exe"
    if not Path(node).exists():pytest.skip("Requires Node or the Playwright driver")
    vendor=Path(__file__).resolve().parents[1]/"mobile_web/static/vendor/jsQR.js"
    value=payload(kind,code)
    image=Image.open(BytesIO(png_data(value))).convert("RGBA")
    script='''
        const jsQR=require(process.argv[1]);
        const rgba=new Uint8ClampedArray(require('fs').readFileSync(0));
        process.stdout.write(jsQR(rgba,Number(process.argv[2]),Number(process.argv[3])).data);
    '''
    result=subprocess.run([node,"-e",script,vendor,str(image.width),str(image.height)],
                          input=image.tobytes(),capture_output=True,check=True,timeout=10)
    assert result.stdout.decode()==f"KHOQR:{kind}:{code}"
    for compact in (False,True):
        pdf=labels_pdf([(value,code,"Tem kiểm thử")]*13,compact=compact,brand=True)
        assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
