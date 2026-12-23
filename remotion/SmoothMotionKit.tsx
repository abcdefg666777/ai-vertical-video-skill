import React from 'react';
import {
  AbsoluteFill,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { V5_THEME } from './VerticalBrowserShell';

export interface CameraKeyframe {
  frame: number;
  scale: number;
  x: number;
  y: number;
}

const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

/**
 * Anti-Freeze Video Clip Wrapper (ClipVideo)
 * Always wraps OffthreadVideo inside <Sequence from={from} layout="none"> so Remotion
 * resets the clip's local frame counter to 0 at `from`, preventing mid/late-video shots
 * from freezing on the last frame when global frame > clip duration.
 */
export const ClipVideo: React.FC<{
  from: number;
  src: string;
  startFrom?: number;
  muted?: boolean;
  style?: React.CSSProperties;
}> = ({ from, src, startFrom = 0, muted = true, style }) => (
  <Sequence from={from} layout="none">
    <OffthreadVideo src={staticFile(src)} startFrom={startFrom} muted={muted} style={style} />
  </Sequence>
);

/**
 * Smooth Cubic-Eased Camera Zoom & Pan Stage (CameraZoomStage)
 * Keeps full-bleed real web pages or videos filling the viewport while smoothly
 * pushing in / panning across key paragraphs or UI elements.
 */
export const CameraZoomStage: React.FC<{
  keyframes: CameraKeyframe[];
  background?: string;
  children: React.ReactNode;
}> = ({ keyframes, background = '#080C16', children }) => {
  const frame = useCurrentFrame();

  let scale = keyframes[0]?.scale ?? 1;
  let x = keyframes[0]?.x ?? 0;
  let y = keyframes[0]?.y ?? 0;

  if (keyframes.length >= 2) {
    if (frame <= keyframes[0].frame) {
      ({ scale, x, y } = keyframes[0]);
    } else if (frame >= keyframes[keyframes.length - 1].frame) {
      ({ scale, x, y } = keyframes[keyframes.length - 1]);
    } else {
      for (let i = 0; i < keyframes.length - 1; i++) {
        const a = keyframes[i];
        const b = keyframes[i + 1];
        if (frame >= a.frame && frame <= b.frame) {
          const rawT = (frame - a.frame) / Math.max(1, b.frame - a.frame);
          const t = easeInOutCubic(rawT);
          scale = a.scale + (b.scale - a.scale) * t;
          x = a.x + (b.x - a.x) * t;
          y = a.y + (b.y - a.y) * t;
          break;
        }
      }
    }
  }

  return (
    <AbsoluteFill style={{ background, overflow: 'hidden' }}>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          transformOrigin: '50% 50%',
          transform: `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px) scale(${scale.toFixed(4)})`,
          willChange: 'transform',
        }}
      >
        {children}
      </div>
    </AbsoluteFill>
  );
};

/**
 * Coordinate-Locked Animated Highlighter (SmoothHighlighter)
 * Place inside the same coordinate container as the screenshot inside CameraZoomStage
 * so it scales and pans in lockstep with zero drift.
 */
export const SmoothHighlighter: React.FC<{
  enterFrame: number;
  durationFrames?: number;
  left: number;
  top: number;
  width: number;
  height: number;
  color?: string;
  borderColor?: string;
}> = ({
  enterFrame,
  durationFrames = 14,
  left,
  top,
  width,
  height,
  color = 'rgba(255, 122, 26, 0.28)',
  borderColor = '#FF7A1A',
}) => {
  const frame = useCurrentFrame();
  if (frame < enterFrame) return null;
  const t = Math.min(1, Math.max(0, (frame - enterFrame) / Math.max(1, durationFrames)));
  const eased = 1 - Math.pow(1 - t, 3);

  return (
    <div
      style={{
        position: 'absolute',
        left,
        top,
        width: Math.round(width * eased),
        height,
        borderRadius: 6,
        background: color,
        borderBottom: `3px solid ${borderColor}`,
        pointerEvents: 'none',
        zIndex: 25,
      }}
    />
  );
};

export interface OrbitCardItem {
  src: string;
  label: string;
  angleDeg: number;
  radiusX: number;
  radiusY: number;
  width?: number;
  height?: number;
  enterOffset?: number;
}

/**
 * Multi-Card Orbital Showcase with Seamless Hero Zoom-In (OrbitCardShowcase)
 */
export const OrbitCardShowcase: React.FC<{
  centerTitle: string;
  centerSub?: string;
  items: OrbitCardItem[];
  enterFrame?: number;
  zoomIntoFirstFrame?: number;
}> = ({ centerTitle, centerSub, items, enterFrame = 0, zoomIntoFirstFrame = 9999 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const localF = Math.max(0, frame - enterFrame);
  const centerP = spring({ frame: localF, fps, config: { damping: 14, stiffness: 190 } });
  const zoomT =
    frame >= zoomIntoFirstFrame
      ? easeInOutCubic(Math.min(1, (frame - zoomIntoFirstFrame) / 14))
      : 0;

  return (
    <AbsoluteFill
      style={{
        background: 'radial-gradient(circle at 50% 48%, #1B2846 0%, #0A101E 58%, #050810 100%)',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          left: '50%',
          top: '48%',
          width: 620,
          height: 520,
          marginLeft: -310,
          marginTop: -260,
          borderRadius: '50%',
          border: '2px dashed rgba(255,122,26,0.28)',
          opacity: (1 - zoomT) * centerP,
          transform: `scale(${(0.82 + 0.18 * centerP).toFixed(3)}) rotate(${(localF * 0.25).toFixed(1)}deg)`,
        }}
      />

      {items.map((it, idx) => {
        const sp = spring({
          frame: Math.max(0, localF - (it.enterOffset ?? idx * 5)),
          fps,
          config: { damping: 14, stiffness: 185 },
        });
        const rad = (it.angleDeg * Math.PI) / 180;
        const bob = Math.sin(localF * 0.08 + idx * 1.4) * 7;
        const cw = it.width ?? 316;
        const ch = it.height ?? 214;

        const baseX = Math.cos(rad) * it.radiusX * sp;
        const baseY = Math.sin(rad) * it.radiusY * sp + bob;

        const isHero = idx === 0;
        const finalX = isHero ? interpolate(zoomT, [0, 1], [baseX, 0]) : baseX * (1 + zoomT * 0.8);
        const finalY = isHero ? interpolate(zoomT, [0, 1], [baseY, 0]) : baseY * (1 + zoomT * 0.8);
        const finalScale = isHero
          ? interpolate(zoomT, [0, 1], [0.75 + 0.25 * sp, 3.15])
          : (0.75 + 0.25 * sp) * (1 - zoomT * 0.4);
        const finalOpacity = isHero ? Math.min(1, sp * 2) : Math.min(1, sp * 2) * (1 - zoomT);

        return (
          <div
            key={it.label}
            style={{
              position: 'absolute',
              left: '50%',
              top: '48%',
              width: cw,
              height: ch,
              marginLeft: -cw / 2,
              marginTop: -ch / 2,
              borderRadius: isHero ? Math.round(18 * (1 - zoomT)) : 18,
              overflow: 'hidden',
              border: `3px solid ${isHero ? '#FF7A1A' : 'rgba(255,255,255,0.28)'}`,
              boxShadow: '0 22px 48px rgba(0,0,0,0.72)',
              transform: `translate(${finalX.toFixed(1)}px, ${finalY.toFixed(1)}px) scale(${finalScale.toFixed(4)})`,
              opacity: finalOpacity,
              zIndex: isHero ? 30 : 12 + idx,
            }}
          >
            <Img src={it.src} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 0,
                padding: '7px 12px',
                background: 'linear-gradient(0deg, rgba(6,9,18,0.92), rgba(6,9,18,0.1))',
                fontFamily: V5_THEME.font,
                fontSize: 22,
                fontWeight: 900,
                color: '#FFFFFF',
                textAlign: 'center',
                opacity: 1 - zoomT,
              }}
            >
              {it.label}
            </div>
          </div>
        );
      })}

      <div
        style={{
          position: 'absolute',
          left: '50%',
          top: '48%',
          width: 248,
          height: 248,
          marginLeft: -124,
          marginTop: -124,
          borderRadius: 54,
          background: 'linear-gradient(145deg, #FF7A1A 0%, #EA580C 100%)',
          border: '5px solid #FFE033',
          boxShadow: '0 0 70px rgba(255,122,26,0.65), 0 24px 48px rgba(0,0,0,0.8)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${((0.68 + 0.32 * centerP) * (1 - zoomT * 0.5)).toFixed(3)})`,
          opacity: (1 - zoomT) * Math.min(1, centerP * 2),
          zIndex: 24,
        }}
      >
        <div style={{ fontFamily: V5_THEME.font, fontSize: 52, fontWeight: 900, color: '#FFFFFF', letterSpacing: -1 }}>
          {centerTitle}
        </div>
        {centerSub && (
          <div style={{ fontFamily: V5_THEME.font, fontSize: 24, fontWeight: 900, color: '#FEF08A', marginTop: 6 }}>
            {centerSub}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

/**
 * Minimal Frosted Glass Corner Tag (FloatingTag)
 */
export const FloatingTag: React.FC<{ text: string; accent?: string }> = ({ text, accent = '#FF7A1A' }) => (
  <div
    style={{
      position: 'absolute',
      left: 22,
      top: 20,
      display: 'inline-flex',
      alignItems: 'center',
      gap: 10,
      padding: '8px 18px',
      borderRadius: 999,
      background: 'rgba(10, 14, 24, 0.72)',
      backdropFilter: 'blur(10px)',
      border: '1.5px solid rgba(255,255,255,0.22)',
      color: '#FFFFFF',
      fontFamily: V5_THEME.font,
      fontSize: 22,
      fontWeight: 900,
      boxShadow: '0 8px 24px rgba(0,0,0,0.38)',
      zIndex: 40,
    }}
  >
    <span style={{ width: 10, height: 10, borderRadius: '50%', background: accent, display: 'inline-block' }} />
    {text}
  </div>
);
