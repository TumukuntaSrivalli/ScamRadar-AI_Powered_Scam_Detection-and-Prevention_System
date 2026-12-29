import React from 'react';

export default function AnalysisReport({ 
  analysisStatus, 
  analysisResult, 
  analysisError, 
  resultBoxRef 
}) {
  if (analysisStatus === 'idle') return null;

  return (
    <div ref={resultBoxRef} className="mt-8 w-full bg-panelbg border border-gray-800 rounded-xl p-6 text-left shadow-2xl scroll-mt-24 font-sans">
      <h2 className="text-2xl font-bold mb-4 text-white flex items-center gap-2">
        <i className="fa-solid fa-file-contract text-accent"></i> AI Threat Analysis Report
      </h2>
      
      <div className="p-4 rounded-lg bg-gray-900/80 border border-gray-800">
        {/* Loading State */}
        {analysisStatus === 'loading' && (
          <div className="py-6 text-center">
            <p className="text-accent animate-pulse font-bold text-base flex items-center justify-center gap-2">
              <i className="fa-solid fa-spinner fa-spin text-xl"></i> ScamRadar AI is inspecting your file with Gemini Vision & Speech models...
            </p>
            <p className="text-gray-500 text-xs mt-2">Checking against known phishing, digital arrest, and financial fraud pattern databases.</p>
          </div>
        )}

        {/* Error State (US 5 AC 2) */}
        {analysisStatus === 'error' && (
          <div className="border-l-4 border-danger p-4 bg-danger/10 rounded-r-lg">
            <h3 className="text-danger font-bold text-sm flex items-center gap-2">
              <i className="fa-solid fa-circle-xmark"></i> Analysis Unavailable
            </h3>
            <p className="mt-1 text-gray-300 text-xs">{analysisError || "Analysis unavailable. Could not connect to ScamRadar backend API."}</p>

            {/* Quick Live Backend Connector */}
            <div className="mt-3 p-3 bg-panelbg/90 border border-gray-700/80 rounded-lg">
              <label className="block text-[11px] font-semibold text-accent mb-1 flex items-center gap-1.5">
                <i className="fa-solid fa-plug text-xs"></i> Connect Live Backend Server:
              </label>
              <div className="flex flex-col sm:flex-row gap-2 mt-1">
                <input 
                  type="url" 
                  placeholder="https://scamradar-backend-xxxx.onrender.com" 
                  defaultValue={typeof window !== 'undefined' ? localStorage.getItem('scamradar_backend_url') || '' : ''}
                  id="direct-backend-url"
                  className="flex-1 bg-darkbg border border-gray-700 focus:border-accent text-white px-3 py-1.5 rounded text-xs outline-none font-mono"
                />
                <button 
                  onClick={() => {
                    const inputEl = document.getElementById('direct-backend-url');
                    const val = inputEl?.value?.trim();
                    if (val) {
                      const clean = val.replace(/\/+$/, '').replace(/\/api$/, '');
                      localStorage.setItem('scamradar_backend_url', clean);
                      alert('Backend URL saved! Reloading to connect...');
                      window.location.reload();
                    } else {
                      localStorage.removeItem('scamradar_backend_url');
                      window.location.reload();
                    }
                  }}
                  className="bg-accent hover:bg-accenthover text-darkbg font-bold px-4 py-1.5 rounded text-xs transition whitespace-nowrap shadow-sm"
                >
                  Save & Retry
                </button>
              </div>
              <p className="text-[10px] text-gray-400 mt-1.5">
                Paste your Render URL above (or set <code className="text-accent">VITE_API_URL</code> in Vercel settings and redeploy).
              </p>
            </div>
          </div>
        )}

        {/* Success State (US 5 AC 1 & US 6 AC 1/2) */}
        {analysisStatus === 'success' && analysisResult && (
          <div className={`border-l-4 ${analysisResult.analysis?.is_scam ? 'border-danger bg-danger/10' : 'border-accent bg-accent/10'} p-5 rounded-r-lg`}>
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-2">
              <h3 className={`${analysisResult.analysis?.is_scam ? 'text-danger' : 'text-accent'} font-bold text-xl flex items-center`}>
                <i className={`fa-solid ${analysisResult.analysis?.is_scam ? 'fa-triangle-exclamation' : 'fa-shield-check'} mr-2 text-2xl`}></i> 
                {analysisResult.analysis?.is_scam ? 'Threat Detected – Likely Scam' : 'Safe – No Scam Detected'}
              </h3>

              <span className={`text-xs px-3 py-1 rounded-full font-bold uppercase tracking-wider ${analysisResult.analysis?.is_scam ? 'bg-danger/20 text-danger border border-danger/30' : 'bg-accent/20 text-accent border border-accent/30'}`}>
                Risk Level: {analysisResult.analysis?.is_scam ? 'High Risk' : 'Low Risk'}
              </span>
            </div>

            <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs text-gray-300 border-t border-gray-800/80 pt-3">
              <div>
                <p>
                  <strong>Estimated Risk Score:</strong>{' '}
                  <span className="text-white font-mono font-bold text-sm">
                    {typeof analysisResult.analysis?.confidence_score === 'number'
                      ? `${analysisResult.analysis.confidence_score}%`
                      : 'N/A'}
                  </span>{' '}
                  <span className="text-[11px] text-gray-400">(AI estimate — not a guarantee)</span>
                </p>
                <p className="mt-1"><strong>Threat Category:</strong> <span className="text-accent font-semibold">{analysisResult.analysis?.category ?? 'Unclassified'}</span></p>
              </div>

              {analysisResult.transcript && (
                <div>
                  <p><strong>Extracted Audio Transcript:</strong></p>
                  <p className="mt-1 italic text-gray-400 font-serif bg-darkbg p-2 rounded border border-gray-800">
                    "{analysisResult.transcript}"
                  </p>
                </div>
              )}
            </div>

            {/* AI Forensic Threat Explanation & Risk Reasoning */}
            {(analysisResult.analysis?.explanation || analysisResult.analysis?.reasoning) && (
              <div className="mt-5 border-t border-gray-800/80 pt-4">
                <h4 className="font-bold text-white text-xs mb-2 uppercase flex items-center gap-1.5 tracking-wider">
                  <i className="fa-solid fa-brain text-accent"></i> AI Threat Assessment & Risk Reasoning:
                </h4>
                <div className={`p-4 rounded-xl border leading-relaxed text-xs space-y-2 ${
                  analysisResult.analysis?.is_scam 
                    ? 'bg-danger/10 border-danger/25 text-gray-200' 
                    : 'bg-emerald-500/10 border-emerald-500/25 text-gray-200'
                }`}>
                  <p className="font-sans leading-relaxed">
                    {analysisResult.analysis?.explanation || analysisResult.analysis?.reasoning}
                  </p>
                </div>
              </div>
            )}

            {/* Key Detected Indicators & Red Flags */}
            {analysisResult.analysis?.red_flags && analysisResult.analysis.red_flags.length > 0 && (
              <div className="mt-5 border-t border-gray-800/80 pt-4">
                <h4 className="font-bold text-white text-xs mb-2 uppercase flex items-center gap-1.5 tracking-wider">
                  <i className={`fa-solid ${analysisResult.analysis?.is_scam ? 'fa-flag text-danger' : 'fa-circle-check text-accent'}`}></i>
                  {analysisResult.analysis?.is_scam ? 'Key Red Flags & Threat Indicators Detected:' : 'Safety Verification Points:'}
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-2">
                  {analysisResult.analysis.red_flags.map((flag, idx) => (
                    <div 
                      key={idx} 
                      className={`p-2.5 rounded-lg border flex items-start gap-2.5 text-xs ${
                        analysisResult.analysis?.is_scam 
                          ? 'bg-darkbg/70 border-red-500/20 text-gray-300' 
                          : 'bg-darkbg/70 border-emerald-500/20 text-gray-300'
                      }`}
                    >
                      <i className={`fa-solid ${analysisResult.analysis?.is_scam ? 'fa-circle-exclamation text-danger' : 'fa-check text-accent'} text-xs mt-0.5 shrink-0`}></i>
                      <span className="leading-snug">{flag}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Safety Action Plan & Recommendations (US 6) */}
            <div className="mt-5 border-t border-gray-800/80 pt-4">
              <h4 className="font-bold text-white text-xs mb-2 uppercase flex items-center gap-1.5 tracking-wider">
                <i className="fa-solid fa-list-check text-accent"></i> Actionable Safety Recommendations & Preventive Defense:
              </h4>

              {analysisResult.analysis?.recommendations && analysisResult.analysis.recommendations.length > 0 ? (
                <ul className="text-xs text-gray-300 space-y-2 bg-darkbg/60 p-3.5 rounded-xl border border-gray-800">
                  {analysisResult.analysis.recommendations.map((tip, idx) => (
                    <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                      <span className="w-5 h-5 rounded-full bg-accent/15 text-accent border border-accent/30 flex items-center justify-center font-bold text-[10px] shrink-0 mt-0.5">
                        {idx + 1}
                      </span>
                      <span>{tip}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-gray-400 italic bg-darkbg/50 p-3 rounded-lg border border-gray-800">
                  No specific safety recommendations available for this scan. Always exercise caution and never share OTPs or passwords.
                </p>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
