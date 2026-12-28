import React from 'react';
import { Download, X } from 'lucide-react';

interface Props {
  open: boolean;
  videoUrl: string | null;
  onClose: () => void;
}

export const VideoModal: React.FC<Props> = ({ open, videoUrl, onClose }) => {
  if (!open || !videoUrl) return null;
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-card" style={{ width: 'min(920px, 92vw)' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <strong style={{ fontSize: 15 }}>360° 光追旋转展示视频</strong>
            <div style={{ fontSize: 12, color: '#6b6b72', marginTop: 2 }}>
              Blender Cycles OptiX · 成品与倒模双版本同台演示
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <a className="btn btn-obsidian" href={videoUrl} download="showcase_turntable.mp4">
              <Download size={14} /> 下载 MP4
            </a>
            <button className="btn" onClick={onClose}>
              <X size={15} /> 关闭
            </button>
          </div>
        </div>
        <div style={{ background: '#140508', padding: 16, display: 'flex', justifyContent: 'center' }}>
          <video
            src={videoUrl}
            controls
            autoPlay
            loop
            muted
            playsInline
            style={{ width: '100%', maxHeight: '72vh', borderRadius: 10, background: '#0e0305' }}
          />
        </div>
      </div>
    </div>
  );
};
