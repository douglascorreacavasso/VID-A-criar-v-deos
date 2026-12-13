"""Aceleracao CUDA opcional para produtos de similaridade de janelas.
   Nao reserva toda a VRAM; usa lotes pequenos e fallback CPU com aviso.
"""
from __future__ import annotations
import numpy as np

class Accelerator:
    def __init__(self,device='auto'):
        self.request=device;self.device='cpu';self.note='NumPy CPU'
        self.torch=None
        if device in ('auto','cuda'):
            try:
                import torch
                if torch.cuda.is_available():
                    self.device='cuda';self.note=f'torch CUDA: {torch.cuda.get_device_name(0)}';self.torch=torch
                elif device=='cuda':self.note='CUDA indisponivel; fallback CPU'
            except ImportError:self.note='torch nao instalado; fallback CPU'
    def window_correlation(self,x,pattern,chunk=8192):
        """Correlacao Pearson por janela; constante -> 0. Eficiente em lote."""
        x=np.asarray(x,dtype=np.float64);p=np.asarray(pattern,dtype=np.float64)
        n=len(x)-len(p)+1
        if n<=0:return np.array([],dtype=float)
        if len(p)<2 or np.std(p)<1e-12:return np.zeros(n)
        if self.device=='cuda':
            torch=self.torch
            try:
                pp=torch.as_tensor(p,device='cuda',dtype=torch.float64)
                pp=pp-pp.mean();pp=pp/torch.linalg.vector_norm(pp).clamp_min(1e-12)
                out=[]
                for off in range(0,n,chunk):
                    # envia apenas a fatia de dados necessaria para essas janelas
                    segment=torch.as_tensor(x[off:min(n,off+chunk)+len(p)-1],device='cuda',dtype=torch.float64)
                    w=segment.unfold(0,len(p),1)
                    centered=w-w.mean(dim=1,keepdim=True)
                    corr=(centered@pp)/torch.linalg.vector_norm(centered,dim=1).clamp_min(1e-12)
                    out.append(corr.clamp(-1,1).cpu().numpy())
                return np.concatenate(out)
            except (RuntimeError,MemoryError) as err:
                self.note=f'fallback CPU apos erro CUDA ({type(err).__name__})'
        # CPU: convolucao e somas cumulativas
        k=len(p);mean=p.mean();p=p-mean;pn=np.linalg.norm(p)
        cs=np.concatenate(([0.],np.cumsum(x,dtype=float)))
        cs2=np.concatenate(([0.],np.cumsum(x*x,dtype=float)))
        win_sum=cs[k:]-cs[:-k];win_var=np.maximum(0,cs2[k:]-cs2[:-k]-win_sum**2/k)
        numer=np.correlate(x,p,'valid')
        denom=np.sqrt(win_var)*pn
        return np.divide(numer,denom,out=np.zeros_like(numer),where=denom>1e-9).clip(-1,1)
