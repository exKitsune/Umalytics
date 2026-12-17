import {readDashboardBytes as read} from './read-dashboard';

self.onmessage=async(event:MessageEvent)=>{
  try{
    const {url,referenceUrl}=event.data;
    const [bytes,referenceBytes]=await Promise.all([
      read(url,'Saved analysis changed or was cleared.'),
      referenceUrl?read(referenceUrl,'Reference bundle is unavailable.'):undefined
    ]);
    // Transfer ownership. Structured-cloning a parsed dashboard copies
    // every sample and explanation before any panel can render.
    self.postMessage({type:'complete',bytes,referenceBytes},
      {transfer:referenceBytes?[bytes.buffer,referenceBytes.buffer]:[bytes.buffer]});
  }catch(error){self.postMessage({type:'error',error:String(error)});}
};
