import { useState } from "react";
import { useI18n } from "../../i18n";
import { Button } from "../../shared/ui";
import { SecureImage } from "../../shared/SecureImage";
import type { CurrentPhoto } from "./contracts";

export function CurrentPhotos({photos,zone,selected,disabled,onPick}:{photos:readonly CurrentPhoto[];zone:string;selected:readonly string[];disabled:boolean;onPick:(ref:string)=>void}) {
  const {t,lang}=useI18n();const [limit,setLimit]=useState(12);const [open,setOpen]=useState(false);
  const ordered=[...photos].sort((a,b)=>Number(b.zone===zone)-Number(a.zone===zone));
  if(!ordered.length)return null;
  return <details className="rounded-control border border-line p-s4" onToggle={e=>{setOpen(e.currentTarget.open);}}>
    <summary className="cursor-pointer font-semibold">{t("capture.currentPhotos")}</summary>
    <p className="text-meta text-ink-2 my-s3">{t("capture.currentPhotosHint")}</p>
    <div className="grid grid-cols-3 gap-s3">{open?ordered.slice(0,limit).map((photo,i)=><Button key={photo.ref} small disabled={disabled||selected.includes(photo.ref)} onClick={()=>{onPick(photo.ref);}} aria-label={t("capture.pickCurrentPhoto",{n:new Intl.NumberFormat(lang).format(i+1)})}>
      <span className="block min-w-0"><SecureImage src={"/api/current/photo/"+encodeURIComponent(photo.ref)} alt="" loading="lazy" className="h-20 w-full rounded object-cover"/>
        <span className="block text-meta break-words line-clamp-2">{photo.text||t(photo.source==="technical"?"capture.technicalPhoto":"capture.infoPhoto")}</span></span>
    </Button>):null}</div>
    {ordered.length>limit?<Button small onClick={()=>{setLimit(n=>n+12);}}>{t("capture.morePhotos")}</Button>:null}
  </details>;
}
