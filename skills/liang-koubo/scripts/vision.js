// macOS Vision 只读本地样帧。每类请求单独报告失败，避免无结果时误报已查。
ObjC.import('Foundation');
ObjC.import('Vision');

function inspect(handler, req) {
  if (!handler.performRequestsError($([req]), null)) throw Error('Vision 请求失败');
  const out = [], results = req.results;
  for (let i = 0; i < results.count; i++) out.push(results.objectAtIndex(i));
  return out;
}

function run(argv) {
  const mode = argv.shift();
  return JSON.stringify(argv.map(path => {
    const url = $.NSURL.fileURLWithPath(path);
    const handler = $.VNImageRequestHandler.alloc.initWithURLOptions(url, $.NSDictionary.dictionary);
    const item = {};
    if (mode === 'captions') {
      try {
        const req = $.VNRecognizeTextRequest.alloc.init;
        req.recognitionLevel = 0;
        req.recognitionLanguages = $(['zh-Hans', 'en-US']);
        req.usesLanguageCorrection = false;
        item.items = inspect(handler, req).map(o => {
          const best = o.topCandidates(1).objectAtIndex(0), b = o.boundingBox;
          return {t: best.string.js, c: best.confidence, x: b.origin.x,
                  y: 1 - b.origin.y - b.size.height, w: b.size.width, h: b.size.height};
        });
      } catch (e) { item.error = String(e); }
      return item;
    }
    try {
      item.faces = inspect(handler, $.VNDetectFaceRectanglesRequest.alloc.init).map(face => {
        const b = face.boundingBox;
        return [b.origin.x, 1 - b.origin.y - b.size.height, b.size.width, b.size.height]
          .map(n => Math.round(n * 10000) / 10000);
      });
    } catch (e) { item.faces_error = String(e); }
    if (mode === 'index') {
      try {
        const req = $.VNRecognizeTextRequest.alloc.init;
        req.recognitionLanguages = $(['zh-Hans', 'en-US']);
        req.usesLanguageCorrection = false;
        item.ocr = inspect(handler, req).map(o => o.topCandidates(1).objectAtIndex(0).string.js);
      } catch (e) { item.ocr_error = String(e); }
      try {
        item.labels = inspect(handler, $.VNClassifyImageRequest.alloc.init)
          .filter(o => o.confidence >= 0.15).slice(0, 8).map(o => o.identifier.js);
      } catch (e) { item.labels_error = String(e); }
    }
    return item;
  }));
}
