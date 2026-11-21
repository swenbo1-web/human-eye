"""015 public locator, reused with the same verified RGB binding."""
from correspondence import raster
from study_io import pixels
import numpy as np

LOCALIZER = dict(difference_floor_max_channel_DN=3, minimum_visible_incident_pixels=8,
    face_domain="front visible triangles with all three IDs in the released same-side context",
    aggregation="per-view excess max-channel sum over incident visible triangles divided by their total visible area",
    selection="largest max-over-two-views score within editable same-side context; smallest source ID breaks exact ties",
    normal_rule="exact decoded RGB equality in both views uses shared zero branch")


def locate(data,current,reference):
    v,f=data["vertices_world"],data["faces"]
    chosen=np.intersect1d(data["context_source_ids"],data["I_ids"])
    selected_faces=np.isin(f,data["context_source_ids"]).all(axis=1)
    signal=np.zeros(len(v),dtype=np.float64)
    exact_zero=True
    details=[]
    for a,b in zip(current,reference,strict=True):
        if a["role"]!=b["role"] or a["camera"]!=b["camera"]:
            raise ValueError("unmatched_shared_fitting_camera")
        p=pixels(a).astype(np.int16)
        q=pixels(b).astype(np.int16)
        raw=np.abs(p-q)
        exact_zero=exact_zero and not raw.any()
        excess=np.maximum(raw.max(axis=2)-LOCALIZER["difference_floor_max_channel_DN"],0)
        front=raster(v,f,a["camera"],p.shape[1],p.shape[0])
        owned=front>=0
        kept=owned & selected_faces[np.maximum(front,0)]
        hits=front[kept]
        area=np.bincount(hits,minlength=len(f)).astype(float)
        energy=np.bincount(hits,weights=excess[kept],minlength=len(f))
        point_area,point_energy=np.zeros(len(v)),np.zeros(len(v))
        for corner in range(3):
            np.add.at(point_area,f[:,corner],area)
            np.add.at(point_energy,f[:,corner],energy)
        score=np.divide(point_energy,point_area,out=np.zeros(len(v)),
                        where=point_area>=LOCALIZER["minimum_visible_incident_pixels"])
        signal=np.maximum(score,signal)
        details.append(dict(role=a["role"],absolute_RGB_sum=int(raw.sum(dtype=np.int64)),
            visible_same_side_pixels=int(kept.sum()),same_side_excess_DN=int(excess[kept].sum(dtype=np.int64)),
            positive_source_scores=int((score[chosen]>0).sum())))
    center=int(chosen[np.argmax(signal[chosen])])
    found=bool(signal[center]>0)
    return center,exact_zero,found,signal,details
