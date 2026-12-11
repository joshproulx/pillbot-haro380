"""Compare no processing, unsharp mask, Wiener and Richardson-Lucy (given the true kernel) and the autoencoder on the
blurred test crops: PSNR, SSIM and CNN naming accuracy. Run from the repo root. Writes ml/results/deblur_results.json."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from deblur import *
from ultralytics import YOLO
net=AE(); net.load_state_dict(torch.load(os.path.join(HERE,'weights','deblur_ae.pt'))); net.eval()
cls=YOLO(os.path.join(HERE,'weights','pill_cls_yolov8n.pt'))
labs=[f.split('/')[-2] for f in tef]
def unsharp(b): g=cv2.GaussianBlur(b,(0,0),3); return np.clip(b+1.5*(b-g),0,1)
def wien(b,r): return np.clip(np.stack([wiener(b[:,:,c],disk(r),0.01) for c in range(3)],2),0,1).astype(np.float32)
def rl(b,r): return np.clip(np.stack([richardson_lucy(b[:,:,c],disk(r),num_iter=15) for c in range(3)],2),0,1).astype(np.float32)
def ae(bs):
    out=[]
    with torch.no_grad():
        for i in range(0,len(bs),24): out+=[a.permute(1,2,0).numpy() for a in net(T(bs[i:i+24]))]
    return out
def classify(imgs):
    rs=cls([ (np.clip(i,0,1)*255).astype(np.uint8)[:,:,::-1] for i in imgs],imgsz=128,verbose=False,batch=64)
    return [r.names[int(r.probs.top1)] for r in rs]
res={}
np.random.seed(1)
for r in [3,6,9,14,20]:
    B=[blur(x,r) for x in te]
    outs={'blurred':B,'unsharp':[unsharp(b) for b in B],'wiener (known PSF)':[wien(b,r) for b in B],'autoencoder (blind)':ae(B)}
    if r<=9: outs['richardson-lucy (known PSF)']=[rl(b,r) for b in B]
    for k,v in outs.items():
        p=np.mean([psnr(a,b,data_range=1) for a,b in zip(te,v)]); s=np.mean([ssim(a,b,channel_axis=2,data_range=1) for a,b in zip(te,v)])
        acc=np.mean([a==b for a,b in zip(classify(v),labs)])
        res.setdefault(k,{})[r]=dict(psnr=float(p),ssim=float(s),acc=float(acc)); print(r,k,round(p,2),round(s,3),round(acc,3),flush=True)
    if r==6:
        sel=[0,120,230,330,420]
        rows=[np.hstack([te[i]]+[outs[k][i] for k in outs]) for i in sel]
        cv2.imwrite(os.path.join(HERE,'results','deblur_examples_r6.png'),(np.vstack(rows)[:,:,::-1]*255).astype(np.uint8))
res['clean_acc']=float(np.mean([a==b for a,b in zip(classify(te),labs)]))
print('clean',res['clean_acc'])
json.dump(res,open(os.path.join(HERE,'results','deblur_results.json'),'w'),indent=1)
# real close-ups: before/after
fs=sorted(glob.glob('runs/2026-12-10/sort/*_b_over_pill.jpg'))[:2]+sorted(glob.glob('runs/2026-12-10/sort/*_d_at_pick_height.jpg'))[:2]
rows=[]
for f in fs:
    im=cv2.imread(f)[:,:,::-1].astype(np.float32)/255; im=cv2.resize(im,(640,360))
    with torch.no_grad(): o=net(T([im]))[0].permute(1,2,0).numpy()
    rows.append(np.hstack([im,unsharp(im),o]))
cv2.imwrite(os.path.join(HERE,'results','deblur_real_closeups.png'),(np.vstack(rows)[:,:,::-1]*255).astype(np.uint8))
