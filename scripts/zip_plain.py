# パスワードなしの版（claude.ai に載せる用）のデータを圧縮して、ページを軽くする
# 使い方：python3 scripts/zip_plain.py 入力.html 出力.html
import sys, re, gzip, base64
src, dst = sys.argv[1], sys.argv[2]
h = open(src, encoding='utf-8').read()
i = h.index('let ALLD='); j = h.index('\nlet ZDATA=null;', i)
data = h[i + len('let ALLD='):j].rstrip().rstrip(';')
z = base64.b64encode(gzip.compress(data.encode('utf-8'), 9)).decode()
h = h[:i] + 'let ALLD=null;' + h[j:].replace('let ZDATA=null;', 'let ZDATA="' + z + '";', 1)
open(dst, 'w', encoding='utf-8').write(h)
print(f'{len(data)/1e6:.1f}MB → {len(z)/1e6:.1f}MB')
