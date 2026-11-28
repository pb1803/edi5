from .diffs import token_windows


def pooled_logits(model, tokenizer, text, device, max_chunks=16, aggregation='mean', legacy=False):
    import torch
    if legacy:
        batch = tokenizer(text, truncation=True, max_length=512, return_tensors='pt')
        return model(**{k:v.to(device) for k,v in batch.items()}).logits[0], 1, 1
    windows, total = token_windows(tokenizer, text, max_chunks=max_chunks)
    logits = []
    for window in windows:
        ids = tokenizer.build_inputs_with_special_tokens(window)
        inp = torch.tensor([ids], device=device)
        logits.append(model(input_ids=inp, attention_mask=torch.ones_like(inp)).logits[0])
    stacked = torch.stack(logits)
    if aggregation == 'max':
        # Pool log-odds, not independent class maxima.
        margin = (stacked[:,1]-stacked[:,0]).max()
        result = torch.stack((margin*0,margin))
    else:
        result = stacked.mean(dim=0)
    return result, len(windows), total


class CodeBERT:
    def __init__(self, checkpoint, name):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.tokenizer = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForSequenceClassification.from_pretrained(name, num_labels=2)
        state = torch.load(checkpoint, map_location='cpu', weights_only=True)
        self.legacy = 'state_dict' not in state
        self.aggregation = state.get('aggregation','mean') if not self.legacy else 'mean'
        self.max_chunks = state.get('max_chunks',16) if not self.legacy else 1
        self.model.load_state_dict(state if self.legacy else state['state_dict'])
        self.model.to(self.device).eval()

    def score(self, text):
        import torch
        with torch.inference_mode():
            logits, used, total = pooled_logits(self.model,self.tokenizer,text,self.device,self.max_chunks,self.aggregation,self.legacy)
            return float(logits.softmax(-1)[1]), used, total
