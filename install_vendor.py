#!/usr/bin/env python3
from pathlib import Path
from urllib.request import urlopen, Request
import sys, shutil
root=Path(__file__).resolve().parent/'vendor'
cdn='https://cdn.jsdelivr.net/npm/'
files={'lunar.js':cdn+'lunar-javascript@1.7.7/lunar.js','chart.umd.js':cdn+'chart.js@4.4.9/dist/chart.umd.js','marked.umd.js':cdn+'marked@15.0.12/lib/marked.umd.js','purify.min.js':cdn+'dompurify@3.2.6/dist/purify.min.js','xlsx.full.min.js':'https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js'}
if '--ocr' in sys.argv:
    files.update({'tesseract.min.js':cdn+'tesseract.js@5.1.1/dist/tesseract.min.js','worker.min.js':cdn+'tesseract.js@5.1.1/dist/worker.min.js'})
    for kind in ['tesseract-core','tesseract-core-simd','tesseract-core-lstm','tesseract-core-simd-lstm']:
        for ext in ['.wasm.js','.wasm']:
            f=kind+ext;files['tesseract-core/'+f]=cdn+'tesseract.js-core@5.1.1/'+f
    for lang in ['chi_sim','eng']:files['lang/'+lang+'.traineddata.gz']='https://tessdata.projectnaptha.com/4.0.0_fast/'+lang+'.traineddata.gz'
failed=[]
for name,url in files.items():
    target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists() and target.stat().st_size>0 and '--force' not in sys.argv:print('已存在',name);continue
    try:
        with urlopen(Request(url,headers={'User-Agent':'yez-workbench vendor setup'}),timeout=60) as response,open(str(target)+'.part','wb') as f:shutil.copyfileobj(response,f)
        Path(str(target)+'.part').replace(target);print('已安装',name)
    except Exception as e:failed.append(name);Path(str(target)+'.part').unlink(missing_ok=True);print('下载失败',name,e)
print('请刷新浏览器。' if not failed else '部分未下载：'+', '.join(failed)+'；联网后重新运行。')
sys.exit(bool(failed))
