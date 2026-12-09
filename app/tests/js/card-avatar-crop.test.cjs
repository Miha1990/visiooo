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

test('rectangular frames match object-fit cover and preserve the same crop at every edge',()=>{
 for(const [fw,fh]of [[400,200],[200,400],[440,70]])for(const [w,h]of [[1200,600],[600,1200],[800,800]])for(const zoom of [1,2.5,5])for(const x of [0,50,100])for(const y of [0,50,100]){
  const b=geometry(w,h,fw,{x,y,zoom},fh),scale=Math.max(fw*.8/w,fh*.8/h)*zoom;
  assert.equal(b.width,w*scale);assert.equal(b.height,h*scale);
  assert.ok(b.left<=fw*.1+.001);assert.ok(b.top<=fh*.1+.001);
  assert.ok(b.left+b.width>=fw*.9-.001);assert.ok(b.top+b.height>=fh*.9-.001);
  // CSS object-position + scale around the same anchor gives these offsets.
  assert.ok(Math.abs(b.left-(fw*.1+(fw*.8-b.width)*x/100))<.001);
  assert.ok(Math.abs(b.top-(fh*.1+(fh*.8-b.height)*y/100))<.001);
 }
});

test('drag distance uses the height of the actual frame, including keyboard movement',()=>{
 const start={x:50,y:50,zoom:2},before=geometry(1000,1000,400,start,200);
 const moved=pan(start,8,-8,1000,1000,400,200),after=geometry(1000,1000,400,moved,200);
 assert.ok(Math.abs(after.left-before.left-8)<.001);assert.ok(Math.abs(after.top-before.top+8)<.001);
 assert.equal(pan(start,9999,9999,1000,1000,400,200).y,0);
 assert.equal(pan(start,-9999,-9999,1000,1000,400,200).y,100);
});
