/* Shared geometry for dragging cards and filling contact rows. */
((root)=>{
  function insertOrder(order,key,anchor='',after=true){
    const current=[...new Set(order||[])];if(key===anchor)return current;
    if(anchor===undefined||anchor===null||anchor===''||!current.includes(anchor))return current.includes(key)?current:[...current,key];
    const next=current.filter(item=>item!==key);next.splice(next.indexOf(anchor)+(after?1:0),0,key);return next;
  }
  function destination(entries,x,y,buttons=false,spaces=[]){
    if(buttons){
      const free=spaces.find(({rect:r})=>x>=r.left-6&&x<=r.right+6&&y>=r.top-6&&y<=r.bottom+6);
      if(free)return {element:free.element,after:free.after,space:free};
    }
    let best=null,distance=Infinity;
    for(const entry of entries){const r=entry.rect;
      if(!r.width||!r.height)continue;
      const dx=Math.max(r.left-x,0,x-r.right),dy=Math.max(r.top-y,0,y-r.bottom),score=dy*dy+dx*dx;
      if(score<distance){distance=score;best=entry;}
    }
    if(!best)return null;
    const r=best.rect,after=buttons&&y>=r.top&&y<=r.bottom?x>r.left+r.width/2:y>r.top+r.height/2;
    return {element:best.element,after};
  }
  function scrollSpeed(y,top,bottom){
    const edge=Math.min(90,(bottom-top)/4);
    return y<top+edge?-Math.ceil(18*Math.min(1,(top+edge-y)/edge)):y>bottom-edge?Math.ceil(18*Math.min(1,(y-bottom+edge)/edge)):0;
  }
  function contactGap(spans,columns=12){let used=0;for(const span of spans){if(used+span>columns)used=0;used=(used+span)%columns;}return used?columns-used:Math.min(columns,spans.at(-1)||6);}
  function contactSpaces(entries,bounds,minWidth,gap=8){
    const rows=[];
    for(const entry of entries){
      if(!entry.rect.width||!entry.rect.height)continue;
      let row=rows.find(row=>Math.abs(row.top-entry.rect.top)<6);
      if(!row){row={top:entry.rect.top,bottom:entry.rect.bottom,entries:[]};rows.push(row);}
      row.bottom=Math.max(row.bottom,entry.rect.bottom);row.entries.push(entry);
    }
    const spaces=[];
    for(const row of rows){
      const sorted=row.entries.sort((a,b)=>a.rect.left-b.rect.left);let left=bounds.left;
      function add(right,element,after){
        if(right-left+1>=minWidth&&row.bottom>row.top)spaces.push({element,after,rect:{left,right,top:row.top,bottom:row.bottom,width:right-left,height:row.bottom-row.top}});
      }
      for(const entry of sorted){add(entry.rect.left-gap,entry.element,false);left=Math.max(left,entry.rect.right+gap);}
      add(bounds.right,sorted.at(-1).element,true);
    }
    return spaces;
  }
  const api={destination,scrollSpeed,contactGap,contactSpaces,insertOrder};
  if(typeof module==='object')module.exports=api;else root.CardEditorDrag=api;
})(typeof window==='object'?window:globalThis);
