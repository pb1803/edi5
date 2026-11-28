"""Identical PR-level pooling in training, evaluation and serving."""
from .diffs import token_windows

DEFAULT_MODEL='microsoft/codebert-base'


def checkpoint_config(state, name=DEFAULT_MODEL):
    if not isinstance(state,dict) or not state: raise ValueError('invalid checkpoint')
    if 'state_dict' not in state:
        return {'legacy':True,'model_name':name,'aggregation':'mean','max_chunks':1,'max_length':512,'overlap':128}
    cfg={'legacy':False,'model_name':state.get('model_name',name),'aggregation':state.get('aggregation','mean'),
         'max_chunks':state.get('max_chunks',16),'max_length':state.get('max_length',512),'overlap':state.get('overlap',128)}
    if cfg['model_name']!=name: raise ValueError('checkpoint model name mismatch')
    if cfg['aggregation'] not in ('mean','max') or not 1<=cfg['max_chunks']<=64 or not 4<=cfg['max_length']<=512 or not 0<=cfg['overlap']<cfg['max_length']-2:
        raise ValueError('invalid checkpoint pooling configuration')
    return cfg


def aggregate_logits(stacked, aggregation='mean'):
    import torch
    if aggregation=='max':
        margin=(stacked[:,1]-stacked[:,0]).max()
        return torch.stack((margin*0,margin))
    if aggregation!='mean': raise ValueError('unsupported pooling')
    return stacked.mean(dim=0)


def pooled_logits(model, tokenizer, text, device, max_chunks=8, aggregation='mean', legacy=False, max_length=512, overlap=128):
    import torch
    if legacy:
        batch=tokenizer(text,truncation=True,max_length=max_length,return_tensors='pt')
        return model(**{k:v.to(device) for k,v in batch.items()}).logits[0],1,1
    windows,total=token_windows(tokenizer,text,max_length=max_length,overlap=overlap,max_chunks=max_chunks)
    # Batch all windows of one PR. Only padding is masked; PR labels stay PR-level.
    ids=[tokenizer.build_inputs_with_special_tokens(w) for w in windows]
    length=max(map(len,ids)); pad=tokenizer.pad_token_id
    inputs=torch.tensor([w+[pad]*(length-len(w)) for w in ids],device=device)
    mask=torch.tensor([[1]*len(w)+[0]*(length-len(w)) for w in ids],device=device)
    logits=model(input_ids=inputs,attention_mask=mask).logits.float()
    return aggregate_logits(logits,aggregation),len(windows),total


class CodeBERT:
    def __init__(self, checkpoint, name=DEFAULT_MODEL, device=None):
        import torch
        from transformers import AutoTokenizer, AutoConfig, AutoModelForSequenceClassification
        self.device=device or ('cuda' if torch.cuda.is_available() else 'cpu')
        state=torch.load(checkpoint,map_location='cpu',weights_only=True)
        cfg=checkpoint_config(state,name)
        self.legacy=cfg.pop('legacy'); self.model_name=cfg.pop('model_name'); self.pooling=cfg
        self.run_id=state.get('run_id') if not self.legacy else None
        self.tokenizer=AutoTokenizer.from_pretrained(name)
        # All trained parameters come from the checkpoint, not a second pretrained download.
        self.model=AutoModelForSequenceClassification.from_config(AutoConfig.from_pretrained(name,num_labels=2))
        self.model.load_state_dict(state if self.legacy else state['state_dict'],strict=True)
        self.model.to(self.device).eval()

    def score(self, text):
        import torch
        with torch.inference_mode():
            logits,used,total=pooled_logits(self.model,self.tokenizer,text,self.device,legacy=self.legacy,**self.pooling)
            return float(logits.float().softmax(-1)[1]),used,total
