"""Independent orthographic ray through a continuous row and column. Supply world and triangles in source order."""
import numpy as np

def rays(mesh,cam,row,col):
 # Invert the delivered clip and view matrices, then intersect all original triangles; no Blender or plugin geometry routines.
 a=mesh['world'][mesh['triangles']];H,W=cam['size_px'][1],cam['size_px'][0];M=np.linalg.inv(np.array(cam['projection_matrix'])@np.array(cam['view_matrix'])); xy=[2*(col+.5)/W-1,1-2*(row+.5)/H]
 o,b=[M@[*xy,z,1.] for z in (-1,1)];o=o[:3]/o[3];b=b[:3]/b[3];length=np.linalg.norm(b-o);d=(b-o)/length;E=a[:,1]-a[:,0];G=a[:,2]-a[:,0];pp=np.cross(d,G);det=np.einsum('ij,ij->i',E,pp);inv=np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-15);ss=o-a[:,0];u=inv*np.einsum('ij,ij->i',ss,pp);qq=np.cross(ss,E);v=inv*(qq@d);t=inv*np.einsum('ij,ij->i',G,qq);eligible=(abs(det)>1e-15)&(u>=-1e-10)&(v>=-1e-10)&(u+v<=1+1e-10)&(t>=0)&(t<=length)
 inds=np.where(eligible)[0];inds=inds[np.argsort(t[inds])]
 return [dict(face=int(i),polygon=int(mesh['polygons'][i]),vertices=mesh['triangles'][i].tolist(),corners=mesh['triangle_loops'][i].tolist(),slot=int(mesh['material_slots'][i]),world=(o+t[i]*d).tolist(),bary=[float(1-u[i]-v[i]),float(u[i]),float(v[i])],front=bool(det[i]>0)) for i in inds]
