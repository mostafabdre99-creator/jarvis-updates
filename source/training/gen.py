import sherpa_onnx as so,numpy as np,glob,os,sys,re,random,pickle,json
from multiprocessing import Pool
def load(d):
    on=glob.glob(d+'/*.onnx')[0]
    return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=on,tokens=d+'/tokens.txt',data_dir=d+'/espeak-ng-data',noise_scale=.8,noise_scale_w=.9),num_threads=1)))
def to16(a):
    s=np.array(a.samples,dtype=np.float32)
    if len(s)<800: return None
    n=int(len(s)*16000/a.sample_rate);s=np.interp(np.arange(n)*a.sample_rate/16000,np.arange(len(s)),s)
    e=np.convolve(np.abs(s),np.ones(160)/160,'same');i=np.where(e>.012*max(1e-3,np.abs(s).max())*3)[0]
    if len(i)<800:return None
    s=s[i[0]:i[-1]];return (s/np.abs(s).max()*.7*32767).astype(np.int16)
P={'ar':['جارفيس','يا جارفيس','جَارْفِيس','جارفس'],'en':['Jarvis','Hey Jarvis','Jar-veese','Jarfees','Zharvees','Ya Jarvis','Jarfis'],
'fr':['Jarvis','Djarvis','Jarfisse','Ya Jarvis','Djarfisse'],'tr':['Carvis','Carfis','Jarvis','Ya Carfis','Jarfis'],'fa':['جارویس','جارفیس','یا جارفیس'],'ur':['جاروس','جارفیس','یا جارفیس'],
'hi':['जार्विस','जारफ़ीस','या जारफ़ीस'],'es':['Yarvis','Yarfis','Ya Yarfis'],'de':['Dscharwis','Dscharfis','Ja Dscharfis'],'it':['Giarvis','Giarfis','Ia Giarfis'],'ru':['Джарвис','Джарфис','Жарвис','Я Джарфис'],'ro':['Gearvis','Jarvis','Gearfis','Ia Jarfis']}
HN={'ar':['جارنا','فارس','جالس','جار','جاري','فارغ','رفيق','يا جماعة','جرس','جامعة','عارفين','جايز','حارس','مدارس','تجارب','يا فارس','جاهز','خمس','أرخص','شارع','عارف','جاب','باريس','نرجس'],
'en':['service','Travis','harvest','jar','carve','garage','jealous','Paris','nervous','jaw','charming','artist','office','Java','marvelous','garden','harness','Elvis','chances','purpose','Mavis','jars'],
'fr':['jardin','janvier','service','jamais','Paris','chance'],'tr':['cami','servis','carsi','garson','Paris'],'es':['ya vas','llave','jarra','gracias'],'de':['ja','Dschungel','Garten'],'it':['giardino','gia','servizio'],'ru':['жарко','сервис','джаз'],'ro':['geam','jar','servis']}
ar=re.findall(r'[\u0600-\u06ff][\u0600-\u06ff ،]{12,80}',''.join(open(f,encoding='utf8').read() for f in ['/mnt/user-data/uploads/bbff5370-jarvis-prompt.md','/home/claude/jarvis/README.md']))
ar+=['كنت أتحدث مع صديقي عن المباراة','افتح الباب من فضلك','أنا رايح السوق بعد الشغل','هنتقابل بكرة الساعة خمسة','إيه رأيك نطلب أكل النهارده','الجو حر جدا','يا ماما أنا جعان','استنى شوية وراجعلك','مين اللي اتصل بيك امبارح','عايز أروح النادي مع أصحابي','المذيع قال إن المباراة اتأجلت','شكرا جزيلا لك على المساعدة']
ar=[t for t in ar if 'جارف' not in t]
en=[l.strip() for f in glob.glob('/tmp/ou/repo/docs/**/*.md',recursive=True)[:80] for l in open(f,encoding='utf8') if re.fullmatch(r"[A-Z][A-Za-z ,']{25,110}\.",l.strip()) and 'arvis' not in l]
en+=['Can you open the window please','What time does the match start','I am going to the store after work','The service is down again today','He told me about it yesterday']
def run(d):
    rng=random.Random(d);lang=re.search(r'piper-(..)_',d).group(1);t=load(d);n=t.num_speakers
    big=n>50;spk=list(range(n));rng.shuffle(spk);out=[]
    if big: spk=spk[:260 if n>500 else 100]
    reps=1 if n>10 else 4 if n>1 else 22 if lang!='ar' else 40
    def go(kind,text,s):
        try:
            a=to16(t.generate(text,sid=s,speed=rng.uniform(.8,1.35)))
            if a is not None: out.append((kind,d,s,text,a))
        except Exception as e: pass
    for s in spk:
        for _ in range(reps):
            ps=P[lang] if n<=10 else rng.sample(P[lang],3)
            for x in ps: go('pos',x,s)
    hn=HN.get(lang,[])
    for x in hn:
        for _ in range(10 if n==1 else 12): go('hard',x,rng.choice(spk))
    txt=ar if lang in('ar','fa','ur') else en
    for _ in range(420 if lang=='ar' else 260 if n>50 else 110): go('neg',rng.choice(txt),rng.choice(spk))
    pickle.dump(out,open('out_'+os.path.basename(d)+'.pkl','wb'));return os.path.basename(d),n,len(out)
if __name__=='__main__':
    print(len(ar),len(en),flush=True)
    with Pool(2) as p:
        for r in p.imap_unordered(run,sorted(glob.glob('vits-piper-*'))+['/tmp/m/vits-piper-ar_JO-kareem-medium','/tmp/m/vits-piper-en_GB-alan-medium','/tmp/m/vits-piper-en_GB-northern_english_male-medium']): print(r,flush=True)
