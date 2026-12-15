"""N5 vocabulary card orientation and safe ruby annotations from source readings."""
import re
from functools import lru_cache
from markupsafe import Markup, escape
HAN=re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々]')
MYANMAR=re.compile(r'[\u1000-\u109f]')
KANA=re.compile(r'[ぁ-ゖァ-ヺー]')
READING=re.compile(r'[ぁ-ゖー /、～]+')
ROMA={}
for letters,kana_text in [('a i u e o','あいうえお'),('ka ki ku ke ko','かきくけこ'),('ga gi gu ge go','がぎぐげご'),('sa shi su se so','さしすせそ'),('za ji zu ze zo','ざじずぜぞ'),('ta chi tsu te to','たちつてと'),('da di du de do','だぢづでど'),('na ni nu ne no','なにぬねの'),('ha hi fu he ho','はひふへほ'),('ba bi bu be bo','ばびぶべぼ'),('pa pi pu pe po','ぱぴぷぺぽ'),('ma mi mu me mo','まみむめも'),('ya yu yo','やゆよ'),('ra ri ru re ro','らりるれろ'),('wa wo','わを')]:
    ROMA.update(zip(letters.split(),kana_text))
for r,k in [('ky','き'),('gy','ぎ'),('sh','し'),('j','じ'),('ch','ち'),('ny','に'),('hy','ひ'),('by','び'),('py','ぴ'),('my','み'),('ry','り')]:
    for v,a in zip('auo','ゃゅょ'):ROMA[r+v]=k+a
ROMA.update({'si':'し','ti':'てぃ','tu':'つ','zi':'じ','hu':'ふ','syu':'しゅ','sya':'しゃ','syo':'しょ','fa':'ふぁ','fi':'ふぃ','fe':'ふぇ','fo':'ふぉ','di':'でぃ','du':'どぅ','che':'ちぇ','she':'しぇ','je':'じぇ','wi':'うぃ','we':'うぇ','va':'ゔぁ','vi':'ゔぃ','vu':'ゔ','ve':'ゔぇ','vo':'ゔぉ','nn':'ん'})
KEYS=sorted(ROMA,key=len,reverse=True)
def kana(s):
    s=s.replace('kinyoubi','kin-youbi').replace('nanyoubi','nan-youbi')
    out='';i=0
    while i<len(s):
        c=s[i];rest=s[i:]
        if c in ' ,~-':i+=1;continue
        if (len(rest)>1 and c==rest[1] and c not in 'aeioun') or rest.startswith('tch'):
            out+='っ';i+=1;continue
        if c=='n' and (len(rest)==1 or rest[1] not in 'aeiouy' or rest.startswith('nn')):
            out+='ん';i+=1;continue
        key=next((k for k in KEYS if rest.startswith(k)),None)
        if not key:raise ValueError('Unrecognized reading: '+s)
        out+=ROMA[key];i+=len(key)
    return out

def hira(s):return ''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s)

def parts(word,reading):
    chunks=re.findall(r'[0-9０-９]+(?:[、,][0-9０-９]+)*[\u3400-\u9fff々]+|[\u3400-\u9fff々]+|[^\u3400-\u9fff々]+',word)
    for i in range(len(chunks)-1):
        if not HAN.search(chunks[i]) and HAN.search(chunks[i+1]):
            m=re.search(r'[0-9０-９]+(?:[、,][0-9０-９]+)*$',chunks[i])
            if m:chunks[i+1]=m.group()+chunks[i+1];chunks[i]=chunks[i][:m.start()]
    chunks=[c for c in chunks if c]
    def anchor(c):
        s=hira(''.join(KANA.findall(c)));p=''
        for k in s:
            if k=='ー':p+='[あいうえお]?'
            elif k=='を':p+='[をお]'
            elif k=='は':p+='[はわ]'
            elif k=='へ':p+='[へえ]'
            else:p+=re.escape(k)
        return p
    @lru_cache(None)
    def align(i,j):
        if i==len(chunks):return () if j==len(reading) else None
        c=chunks[i]
        if HAN.search(c):
            for end in range(j+1,len(reading)+1):
                tail=align(i+1,end)
                if tail is not None:return ((c,reading[j:end]),)+tail
        else:
            m=re.match(anchor(c),reading[j:])
            if m:
                tail=align(i+1,j+len(m.group()))
                if tail is not None:return ((c,''),)+tail
        return None
    return align(0,0)

def convert(front,back):
    if MYANMAR.search(front):return None
    lines=back.splitlines()
    if len(lines)!=2 or not MYANMAR.search(lines[1]) or not re.fullmatch(r'[a-z ,~/\-]+',lines[0]):return None
    word=front.strip();meaning=lines[1].strip()
    if not HAN.search(word):return meaning,word
    reading=' / '.join(kana(r.strip()) for r in lines[0].split('/'))
    result=word+'\n'+reading
    if '<ruby>' not in str(ruby_back(result)):
        raise ValueError('Cannot align reading for '+word)
    return meaning,result

def ruby_back(value):
    lines=value.splitlines()
    if len(lines)!=2 or not HAN.search(lines[0]) or not READING.fullmatch(lines[1]):return escape(value)
    word,reading=lines
    if ' / ' in reading:
        m=re.fullmatch(r'([～~]?)(.+)',word)
        if not m:return escape(value)
        return escape(m[1])+Markup('<ruby>{}<rt>{}</rt></ruby>').format(m[2],reading)
    result=parts(word,reading)
    if not result:return escape(value)
    return Markup('').join(Markup('<ruby>{}<rt>{}</rt></ruby>').format(c,r) if r else escape(c) for c,r in result)

def reformat_imported(con):
    """Only imported N5 vocabulary; never replace IDs, images or activity records."""
    rows=con.execute("""SELECT ca.id,ca.front,ca.back FROM cards ca
      JOIN deck_sequence s ON s.deck_id=ca.deck_id
      JOIN curriculum_tracks t ON t.lesson_id=s.lesson_id AND t.track='vocabulary'
      JOIN courses c ON c.id=t.course_id AND c.level='N5'
      WHERE s.position BETWEEN 1 AND 25 ORDER BY ca.id""").fetchall()
    changes=[];unchanged=0
    for r in rows:
        value=convert(r["front"],r["back"])
        if value:changes.append((*value,r["id"]))
        else:unchanged+=1
    con.executemany("UPDATE cards SET front=?,back=? WHERE id=?",changes)
    return len(changes),unchanged
