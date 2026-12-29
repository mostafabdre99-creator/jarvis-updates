import numpy as np,glob,sys,time,pickle,warnings,collections;warnings.filterwarnings('ignore')
from sklearn.neural_network import MLPClassifier
sys.path.insert(0,'/home/claude/jarvis');from backend.wake_model import WakeModel
from feat import noise
rng=np.random.default_rng(1);P=[];N=[]
for f in sorted(glob.glob('feat_*.npz')):
    d=np.load(f);t=~d['H'];x=d['X'][t];y=d['Y'][t];P.append(x[y==1]);N.append(x[y==0])
for f in sorted(glob.glob('nf_*.npy')):N.append(np.load(f))
P=np.concatenate(P).astype(np.float32);N=np.concatenate(N).astype(np.float32)
M=WakeModel();Z=[]
for i in range(200):
    w=M.windows(M.embeddings(np.clip(noise(48000,rng)*10**rng.uniform(.5,3.8),-32767,32767).astype(np.int16)));Z.append(w[::2])
N=np.concatenate([N]+Z);mu=np.concatenate([P,N]).mean(0);sd=np.concatenate([P,N]).std(0)+1e-3
P=(P-mu)/sd;N=(N-mu)/sd;print(P.shape,N.shape,flush=True)
nets=[]
sel=rng.permutation(len(N))[:180000]
for rnd in range(3):
    t=time.time();n=N[sel];rep=max(1,round(len(n)/len(P)/6))
    X=np.concatenate([n]+[P]*rep);Y=np.r_[np.zeros(len(n)),np.ones(len(P)*rep)].astype(int)
    m=MLPClassifier((128,48),alpha=1e-2,batch_size=512,max_iter=10 if rnd<2 else 16,random_state=rnd).fit(X,Y)
    s=np.concatenate([m.predict_proba(N[i:i+50000])[:,1] for i in range(0,len(N),50000)]);hard=np.where(s>.1)[0]
    print(rnd,'fit',round(time.time()-t),'neg>.5',(s>.5).sum(),'hard',len(hard),'pos rec',(m.predict_proba(P)[:,1]>.5).mean(),flush=True)
    sel=np.concatenate([rng.permutation(len(N))[:170000],np.repeat(hard,6)])
w={}
for i,(a,b) in enumerate(zip(m.coefs_,m.intercepts_)): w[f'w{i}']=a.astype(np.float32);w[f'b{i}']=b.astype(np.float32)
np.savez('/home/claude/jarvis/models/wake/jarvis.npz',layers=len(m.coefs_),mean=mu.astype(np.float32),std=sd.astype(np.float32),threshold=.5,**w)
