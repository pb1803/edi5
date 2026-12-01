"""Portable TF-IDF/LR inference with hashed vocabulary keys (no literal training terms)."""
import hashlib
import re
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.special import expit


def feature_key(term):
    return int.from_bytes(hashlib.blake2b(term.encode('utf-8'),digest_size=8).digest(),'little')


class PortableTfidf:
    def __init__(self,path):
        with np.load(Path(path),allow_pickle=False) as data:
            self.keys=data['keys']; self.idf=data['idf']; self.coef=data['coef']; self.bias=float(data['bias'])
        self.index={int(k):i for i,k in enumerate(self.keys)}
        self.classes_=np.array([0,1])

    def predict_proba(self,texts):
        scores=[]
        for text in texts:
            tokens=re.findall(r'(?u)\b\w\w+\b',text.lower())
            counts=Counter(tokens)
            counts.update(a+' '+b for a,b in zip(tokens,tokens[1:]))
            found=[(self.index[k],count) for term,count in counts.items() if (k:=feature_key(term)) in self.index]
            if found:
                indices=np.array([i for i,_ in found]); vals=(1+np.log([n for _,n in found]))*self.idf[indices]
                margin=float(np.dot(vals,self.coef[indices])/np.linalg.norm(vals))+self.bias
            else: margin=self.bias
            p=expit(margin); scores.append([1-p,p])
        return np.asarray(scores)
