"""Подсказки по списку наименований выбранного раздела."""

import json
from utils import _esc


def search_box(q, names):
    return (
        '''
<style>
.stock-query{position:relative;flex:1;min-width:min(210px,100%)}
.stock-query input.search{width:100%;min-width:0;box-sizing:border-box}
#stock-options{position:absolute;top:calc(100% + 4px);left:0;right:0;z-index:20;max-height:min(320px,42vh);overflow:auto;background:var(--surface-0);border:1px solid var(--border-color);border-radius:10px;box-shadow:0 10px 24px #0002}
#stock-options [role=option]{padding:12px;cursor:pointer;overflow-wrap:anywhere;color:var(--text-primary)}
#stock-options [role=option]:hover,#stock-options [aria-selected=true]{background:var(--surface-1);box-shadow:inset 3px 0 var(--accent)}
</style>
<div class="stock-query">
<input type="text" name="q" id="stock-q" autocomplete="off" class="search" role="combobox"
 aria-label="Поиск по складу" aria-expanded="false" aria-autocomplete="list" aria-controls="stock-options"
 placeholder="Поиск по складу…" title="Название, место хранения, накладная или номер" value="'''
        + _esc(q)
        + """">
<div id="stock-options" role="listbox" hidden></div></div>
<script>
(()=>{
 const input=document.getElementById('stock-q'),list=document.getElementById('stock-options');
 const fold=s=>s.toLowerCase().replaceAll('ё','е');
 const names="""
        + json.dumps(names, ensure_ascii=False).replace("<", "\\u003c")
        + """;
 const index=names.map(name=>[name,fold(name)]);
 let pos=-1;
 function close(){
   list.hidden=true;pos=-1;
   input.setAttribute('aria-expanded','false');
   input.removeAttribute('aria-activedescendant');
 }
 function select(name){input.value=name;close();input.form.requestSubmit();}
 function show(){
   close(); list.replaceChildren();
   const q=fold(input.value.trim());
   if(!q) return;
   const first=[],other=[];
   for(const [name,value] of index){
     if(value.startsWith(q)) first.push(name);
     else if(other.length<12 && value.includes(q)) other.push(name);
     if(first.length===12) break;
   }
   for(const name of first.concat(other).slice(0,12)){
     const option=document.createElement('div');
     option.id='stock-opt-'+list.childElementCount;
     option.setAttribute('role','option');
     option.textContent=name;
     option.onmousedown=e=>e.preventDefault();
     option.onclick=()=>select(name);
     list.append(option);
   }
   if(list.childElementCount){list.hidden=false; input.setAttribute('aria-expanded','true');}
 }
 input.addEventListener('input',show);
 input.addEventListener('focus',show);
 input.addEventListener('keydown',e=>{
   if(e.isComposing)return;
   if(e.key==='Escape'){close();return;}
   if(e.key==='Enter'&&pos>=0){e.preventDefault();select(list.children[pos].textContent);return;}
   if(!['ArrowDown','ArrowUp'].includes(e.key))return;
   if(list.hidden)show();
   if(list.hidden)return;
   e.preventDefault();
   const n=list.childElementCount;
   pos=e.key==='ArrowDown'?(pos+1)%n:pos<=0?n-1:pos-1;
   Array.from(list.children).forEach((el,i)=>el.setAttribute('aria-selected',String(i===pos)));
   input.setAttribute('aria-activedescendant',list.children[pos].id);
   list.children[pos].scrollIntoView({block:'nearest'});
 });
 document.addEventListener('pointerdown',e=>{if(!input.parentElement.contains(e.target))close();});
 input.addEventListener('blur',()=>setTimeout(()=>{if(document.activeElement!==input)close();},180));
})();
</script>"""
    )
