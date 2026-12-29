import sys,pickle,glob,numpy as np,collections
sys.path.insert(0,'/home/claude/jarvis');from backend.wake_model import WakeModel,LEAD
M=WakeModel();rng=np.random.default_rng(0);L=np.random.default_rng(0).normal(0,12,LEAD).astype(np.int16)
def pr(x):return M.classify(M.windows(M.embeddings(np.concatenate([L,x,L[:3200]]))))
P=[];N=[];H=[]
for f in sorted(glob.glob('clips_*.pkl')):
    C=pickle.load(open(f,'rb'));rng.shuffle(C)
    P+=[(d,t,pr(x)) for _,d,t,x in [c for c in C if c[0]][:40]];q=[c for c in C if not c[0]][:40]
    for _,d,t,x in q:(H if len(t)<11 else N).append(pr(x))
nat=[]
for f in sorted(glob.glob('nclip_*.pkl')):
    C=pickle.load(open(f,'rb'));rng.shuffle(C)
    for _,d,t,x in C[:130]:(nat if len(t.split())>5 and t[-1] in '.!?' else N).append(pr(x))
print(len(P),len(N),len(H),len(nat))
for k in(1,2,3):
    g=lambda p:np.convolve(p,np.ones(k)/k,'valid').max() if len(p)>=k else 0
    a=[(d,g(p)) for d,t,p in P];n=[g(p) for p in N];h=[g(p) for p in H];q=[g(p) for p in nat]
    for th in(.5,.7,.8,.9,.95):
        print(k,th,'recall',round(np.mean([s>=th for _,s in a]),3),'arabic',round(np.mean([s>=th for d,s in a if '/ar' in d or 'ar_JO' in d]),3),'| adversarial+arabic FP',round(np.mean(np.array(n)>=th),3),'similar',round(np.mean(np.array(h)>=th),3),'natural en',round(np.mean(np.array(q)>=th),3))
