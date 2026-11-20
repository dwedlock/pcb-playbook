import numpy as np, sys
from probe import sim
def metrics(f,p):
    d=sim(f,p); t=d[:,0]*1e3; o=d[:,1]; I=-d[:,-1]
    W=lambda a,b:(t>=a)&(t<=b)
    vs=o[W(78,79.9)].mean()
    return dict(start_os=o[W(1,79.9)].max()-vs, dip=vs-o[W(80,89.9)].min(), rel_os=o[W(90,104.9)].max()-vs,
                ring=np.ptp(o[W(87,89.9)]), ring2=np.ptp(o[W(100,104.9)]), ipk=I[W(105,114.9)].max(), icc=I[W(112,114.9)].mean(),
                iccpp=np.ptp(I[W(110,114.9)]), sc_os=o[W(115,119.9)].max()-vs)
if __name__=="__main__":
    f=sys.argv[1]
    for arg in sys.argv[2:]:
        p=dict(a.split("=") for a in arg.split(",")) if arg!="-" else {}
        m=metrics(f,p)
        print("%-44s "%arg+" ".join("%s=%.3f"%kv for kv in m.items()))
