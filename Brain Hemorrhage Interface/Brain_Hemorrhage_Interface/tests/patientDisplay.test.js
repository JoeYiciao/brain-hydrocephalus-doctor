import test from 'node:test';
import assert from 'node:assert/strict';
import {createPatientSceneTransform, sliceDisplay, displaySliceIndex} from '../src/utils/patientDisplay.js';
const geometry = signs => ({direction:[signs[0],0,0,0,signs[1],0,0,0,signs[2]], axis_signs_xyz:signs,native_axes_supported:true});
test('37: native increasing Z points down; displayed index increases up', () => {
    const g=geometry([1,-1,-1]);
    const t=createPatientSceneTransform([37,512,512],[.46875,.46875,5],g);
    assert.ok(t.mapSourceToScene([0,120,120])[1] > t.mapSourceToScene([180,120,120])[1]);
    assert.deepEqual(sliceDisplay('z',g),{reverse:true,flipX:false,flipY:true});
    assert.equal(displaySliceIndex(0,37,true),36);
    assert.equal(displaySliceIndex(36,37,true),0);
    for(let i=0;i<37;i++) assert.equal(displaySliceIndex(displaySliceIndex(i,37,true),37,true),i);
    assert.deepEqual(sliceDisplay('y',g),{reverse:true,flipX:false,flipY:true});
    assert.deepEqual(sliceDisplay('x',g),{reverse:false,flipX:true,flipY:true});
});
test('36: all slice orders and pixel orientations remain unchanged', () => {
    const g=geometry([1,1,1]);
    for(const a of ['x','y','z']) assert.deepEqual(sliceDisplay(a,g),{reverse:false,flipX:false,flipY:false});
    for(let i=0;i<53;i++) assert.equal(displaySliceIndex(i,53,false),i);
    const t=createPatientSceneTransform([53,512,512],[.488281,.488281,3],g);
    const [z,y,x]=[30,50,80], c=t.center, s=t.scale;
    assert.deepEqual(t.mapSourceToScene([z,y,x]),[(x-c[2])*s,(z-c[0])*s,-(y-c[1])*s]);
});
test('3D uses full oblique direction for every point and rejects missing metadata', () => {
    const g=geometry([1,1,1]); g.direction=[1,0,0,0,.998440762,.055821539,0,-.055821539,.998440762];
    const t=createPatientSceneTransform([53,512,512],[.488281,.488281,3],g);
    const c=t.center, s=t.scale;
    const p=t.mapSourceToScene([c[0]+3,c[1],c[2]]);
    assert.ok(Math.abs(p[1]-3*.998440762*s)<1e-8);
    assert.ok(Math.abs(p[2]+3*.055821539*s)<1e-8);
    assert.equal(createPatientSceneTransform([1,1,1],[1,1,1],null),null);
    assert.equal(sliceDisplay('z',{...g,native_axes_supported:false}),null);
});
