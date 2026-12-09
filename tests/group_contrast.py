CONTRAST = r"""e=>{
 const rgb=c=>{const canvas=document.createElement('canvas');canvas.width=canvas.height=1;const ctx=canvas.getContext('2d');ctx.fillStyle=c;ctx.fillRect(0,0,1,1);return [...ctx.getImageData(0,0,1,1).data].slice(0,3)};
 const lum=c=>rgb(c).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
 const a=lum(getComputedStyle(e).color),b=lum(getComputedStyle(e.closest('.hg-bubble')||e).backgroundColor);
 return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
}"""
