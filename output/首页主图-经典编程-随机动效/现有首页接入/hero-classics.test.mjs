import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

// 直接加载同目录下的交付模块，在内存中模拟同一标签页的连续刷新。
const source = await readFile(new URL('./hero-art.js', import.meta.url), 'utf8');
const store = new Map();
async function refresh(i, blocked=false) {
  const storage = blocked ? '{getItem(){throw Error()},setItem(){throw Error()}}' :
    '{getItem(){return '+JSON.stringify(store.get('value') || null)+'},setItem(_,v){this.value=v}}';
  const code = 'const window = {sessionStorage:'+storage+'};\n'+source+
    '\nexport const savedState = window.sessionStorage.value;\n// visit '+i;
  const scene = await import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'));
  if (!blocked) store.set('value',scene.savedState);
  return scene;
}

test('连续刷新五版各一次，换轮时不重复上一版',async()=>{
  const all = ['fibonacci','flower','hanoi','koch','tree'];
  const seen = [];
  for(let i=0;i<25;i++) {
    const scene=await refresh(i);
    assert.equal(scene.duration,12);
    assert.notEqual(scene.activeScene,seen.at(-1));
    seen.push(scene.activeScene);
    if(seen.length%5===0)assert.deepEqual(seen.slice(-5).sort(),all);
    assert.equal(typeof scene.drawSketch,'function');
    assert.equal(typeof scene.drawScreen,'function');
  }
  assert.notEqual(seen[0],'flower');
});

test('标签页存储被禁用也能选择可用场景',async()=>{
  const scene=await refresh(26,true);
  assert.ok(['fibonacci','koch','tree','hanoi','flower'].includes(scene.activeScene));
});

