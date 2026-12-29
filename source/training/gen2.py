import re,glob,random,pickle,sys,os
import gen
from multiprocessing import Pool
S='أنا إنت أخويا صاحبي المدير الجار الولد البنت الدكتور المدرس عمي خالتي الراجل الست الحارس السواق المهندس فارس كريم سارة ياسر جابر جورج ماجد نرجس محمد الموظف اللاعب الحكم الرئيس الوزير الطالب'.split()
Vb='راح جاب شاف اشترى فتح قفل كتب قرأ سمع لعب ساعد كلم وصل رجع سافر طبخ نسي عرف سأل باع جرب جهز خرج دخل غسل صلح شغل طلب دفع كسر رسم جمع حجز جري رفع'.split()
O='العربية البيت المدرسة الكتاب الأكل القهوة التلفزيون الموبايل الجامعة الشارع المفتاح الجرنان الجزمة الفلوس الشنطة الباب الشباك المباراة الفيلم الجهاز الورق السوق المستشفى المطعم الجنينة التذكرة الرسالة الصورة الجاكيت السجادة الدرج الجبنة العصير المرجيحة الفارس'.split()
A='امبارح النهارده بكرة الصبح بالليل بسرعة لوحده مع أصحابه قبل الضهر في الإجازة بعد الشغل من غير ما يقول تاني على طول الأسبوع اللي فات'.split('  ')[0].split()
Q=['هل','ليه','إمتى','فين','عشان كده','بس','يعني','طيب','والله','بصراحة','لو سمحت','على فكرة','المهم إن','أظن إن','قالوا إن']
W2='جزء جري جارتنا جارح تجارة تجاري إجراء جراحة خارج خارجي معارف تعارف مصارف عوارض جارية حارة نظارة فيزا فيس فيه جيش جايب جاي أجازة رفيع حريف خريف ظريف شريف عفاريت كفارة سفارة مفارش جوارب جرافيك جراج جارسون برجر جرجير جواز فارسي فرنسيس نفيس باريس عباس جالاكسي جيم جوجل جميل'.split()
def arab(r):
    k=r.random()
    if k<.2:return ' '.join(r.sample(W2,r.randint(2,4)))
    x=[r.choice(S),r.choice(Vb),r.choice(O)]
    if r.random()<.6:x.insert(0,r.choice(Q))
    if r.random()<.5:x.append(r.choice(A))
    if r.random()<.35:x.insert(r.randint(0,len(x)),r.choice(W2))
    return ' '.join(x)
EN=[]
for f in glob.glob('/tmp/ou/repo/docs/**/*.md',recursive=True)+glob.glob('/usr/share/doc/**/*.txt',recursive=True)[:100]:
    if not os.path.isfile(f): continue
    for x in re.split(r'(?<=[.!?])\s+',re.sub(r'[`*_#>|]','',open(f,encoding='utf8',errors='ignore').read())):
        x=x.replace('\n',' ').strip()
        if re.fullmatch(r"[A-Za-z][A-Za-z ,'\-]{18,120}[.!?]",x) and 'arvis' not in x:EN.append(x)
EN=sorted(set(EN));EW='jar jars jarring job jazz just jogging jaguar jacket January carve carving marvel marvelous nervous service surface harvest starving travel Travis Davis Elvis Mavis Avis Clovis clever chalice charge charges chart charcoal garbage garlic garnish garment guard gravy gravis artist artists arvy larvae parsley parking barking justice Janice Harris Paris jeans journey journal jarhead George Georgia German gypsy virus obvious previous'.split()
def eng(r): return r.choice(EN) if r.random()<.75 else ' '.join(r.sample(EW,r.randint(2,4)))
def run(a):
    d,n,seed=a;r=random.Random(seed);t=gen.load(d);out=[];ar='ar_JO' in d or 'fa_IR' in d or 'ur_PK' in d
    for _ in range(n):
        x=arab(r) if ar else eng(r);s=r.randrange(t.num_speakers)
        try:
            w=gen.to16(t.generate(x,sid=s,speed=r.uniform(.85,1.4)))
            if w is not None:out.append(('neg',d,s,x,w))
        except Exception:pass
    pickle.dump(out,open(f'out_N{seed}.pkl','wb'));return d,len(out)
if __name__=='__main__':
    print(len(EN),flush=True);J=[];M='/tmp/m/vits-piper-'
    for i,(d,n) in enumerate([(M+'ar_JO-kareem-medium',900),('vits-piper-ar_JO-kareem-low',900),('vits-piper-en_US-libritts_r-medium',600),('vits-piper-en_GB-vctk-medium',600),('vits-piper-fa_IR-amir-medium',350),('vits-piper-fa_IR-gyro-medium',350),('vits-piper-en_US-l2arctic-medium',450),('vits-piper-en_US-arctic-medium',350),(M+'en_GB-alan-medium',300),('vits-piper-ur_PK-fasih-medium',250),('vits-piper-ar_JO-SA_miro-high',220),('vits-piper-ar_JO-SA_dii-high',150),(M+'en_GB-northern_english_male-medium',200),('vits-piper-fa_IR-ganji-medium',200)]):J.append((d,n,900+i))
    with Pool(2) as p:
        for r in p.imap_unordered(run,J):print(r,flush=True)
