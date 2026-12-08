const {test}=require('node:test'),assert=require('node:assert/strict');
const {geometry,pan}=require('../../static/card-avatar-crop.js');
test('portrait and landscape images cover the circular frame at every drag limit',()=>{
 for(const [w,h]of [[1200,600],[600,1200],[800,800]])for(const zoom of [1,2.5,5])for(const x of [0,50,100])for(const y of [0,50,100]){
  const b=geometry(w,h,400,{x,y,zoom});assert.ok(b.left<=40+.001);assert.ok(b.top<=40+.001);assert.ok(b.left+b.width>=360-.001);assert.ok(b.top+b.height>=360-.001);
 }
});
test('dragging moves the image with the finger and clamps at the edge without blank areas',()=>{
 const start={x:50,y:50,zoom:1},moved=pan(start,80,0,1200,600,400);
 assert.equal(moved.x,25);assert.equal(moved.y,50);assert.equal(geometry(1200,600,400,moved).left-geometry(1200,600,400,start).left,80);
 assert.equal(pan(start,9999,9999,1200,600,400).x,0);assert.equal(pan(start,-9999,-9999,1200,600,400).x,100);
 assert.deepEqual(start,{x:50,y:50,zoom:1});
});
test('zoom makes both axes draggable even for a square photo',()=>{
 const b=geometry(1000,1000,400,{x:50,y:50,zoom:2});assert.equal(b.width,640);assert.equal(b.height,640);
 const moved=pan({x:50,y:50,zoom:2},32,-64,1000,1000,400);assert.equal(moved.x,40);assert.equal(moved.y,70);
});
