import { useEffect, useRef, useState } from "react";
import { standApi } from "../api/stand";
import { useI18n } from "../i18n";
import { Button } from "./ui";
import { inMiniApp } from "./miniHost";

/** Recording is only transcription; the user reviews and saves the resulting text. */
export function VoiceInput({onText,onBusy,disabled=false}:{onText:(text:string)=>void;onBusy:(busy:boolean)=>void;disabled?:boolean}) {
  const {t}=useI18n();
  const [phase,setPhase]=useState<"idle"|"starting"|"recording"|"transcribing">("idle");
  const [error,setError]=useState("");
  const cancel=useRef<()=>void>(()=>undefined);
  const stop=useRef<()=>void>(()=>undefined);
  useEffect(()=>{
    const leave=()=>{cancel.current();setPhase("idle");};
    window.addEventListener("decimus:native",leave);
    return ()=>{window.removeEventListener("decimus:native",leave);cancel.current();};
  },[]);
  const supported=inMiniApp && typeof MediaRecorder!=="undefined" && typeof navigator.mediaDevices !=="undefined" && typeof navigator.mediaDevices.getUserMedia==="function";
  async function begin() {
    setError("");setPhase("starting");onBusy(true);
    let stream:MediaStream|undefined;
    let timer:ReturnType<typeof setTimeout>|undefined;
    let recorder:MediaRecorder|undefined;
    const abort=new AbortController();
    const release=()=>{clearTimeout(timer);stream?.getTracks().forEach(track=> { track.stop(); });};
    cancel.current=()=>{abort.abort();if(recorder?.state==="recording")recorder.stop();release();onBusy(false);};
    try {
      stream=await navigator.mediaDevices.getUserMedia({audio:true});
      if(abort.signal.aborted){release();return;}
      const mime=["audio/webm;codecs=opus","audio/mp4"].find(type=>MediaRecorder.isTypeSupported(type));
      recorder=new MediaRecorder(stream,mime?{mimeType:mime}:{});
      const chunks:Blob[]=[];
      recorder.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
      recorder.onstop=()=>{
        release();if(abort.signal.aborted)return;
        const audio=new Blob(chunks,{type:recorder?.mimeType ?? "audio/webm"});
        if(audio.size<800){setError(t("voice.empty"));setPhase("idle");onBusy(false);return;}
        setPhase("transcribing");
        void standApi.transcribe(audio,abort.signal).then(text=>{if(!abort.signal.aborted)onText(text);})
          .catch((err:unknown)=>{if(!abort.signal.aborted)setError(err instanceof Error && err.message?err.message:t("voice.error"));})
          .finally(()=>{if(!abort.signal.aborted){setPhase("idle");onBusy(false);}});
      };
      recorder.onerror=()=>{release();if(!abort.signal.aborted){setError(t("voice.error"));setPhase("idle");onBusy(false);}};
      stop.current=()=>{if(recorder?.state==="recording")recorder.stop();};
      recorder.start();setPhase("recording");timer=setTimeout(()=> { stop.current(); },60_000);
    } catch {release();if(!abort.signal.aborted){setError(t("voice.permission"));setPhase("idle");onBusy(false);}}
  }
  if(!supported)return <p className="text-meta text-ink-2">{t("voice.unavailable")}</p>;
  return <div className="mt-s3">
    <Button small disabled={(disabled&&phase==="idle")||phase==="starting"||phase==="transcribing"}
      onClick={()=>{if(phase==="recording")stop.current();else void begin();}}>
      {t(phase==="recording"?"voice.stop":phase==="transcribing"?"voice.busy":"voice.start")}
    </Button>
    {error?<p role="alert" className="text-meta mt-s3">{error}</p>:null}
  </div>;
}
