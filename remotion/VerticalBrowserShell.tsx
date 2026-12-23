import React from 'react';
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

/* ============================================================================
 * V5.6 Vertical Retro Browser Shell (9:16 1080x1920)
 * - Diagonal seamless drifting brand watermark background
 * - Optional voice-reactive peeking mascot on top-left
 * - Dedicated non-overlapping 86px subtitle dock (dockSubtitle=true)
 * - Permanent two-column viral hook footer banner
 * ============================================================================ */

export const V5_THEME = {
  bg: '#06070A',
  ink: '#0B0D12',
  border: '#11141B',
  barBg: '#F4F5F7',
  accent: '#FF7A1A',       // Flame Orange
  accentBright: '#FF9233', // Subtitle / Highlight Bright Orange
  emerald: '#10B981',
  font: '"Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif',
  mono: '"Bahnschrift", "Consolas", "Cascadia Code", monospace',
} as const;

export const VerticalBrowserShell: React.FC<{
  hookLine1: string;
  hookLine2: string;
  brandName?: string;
  subtitle?: string;
  subtitleAccent?: string;
  tabLabel?: string;
  /** Optional relative path inside public/ for a peeking mascot PNG */
  mascotSrc?: string;
  voiceEnergy?: number;
  /** Default true: reserves a dedicated 86px subtitle dock below viewport to prevent occluding bottom UI inputs */
  dockSubtitle?: boolean;
  accentColor?: string;
  children: React.ReactNode;
}> = ({
  hookLine1,
  hookLine2,
  brandName = 'AI Studio',
  subtitle,
  subtitleAccent,
  tabLabel,
  mascotSrc,
  voiceEnergy = 0,
  dockSubtitle = true,
  accentColor = V5_THEME.accent,
  children,
}) => {
  const f = useCurrentFrame();
  const tileW = 340;
  const driftX = (f * 1.85) % tileW;
  const mascotBob = -voiceEnergy * 8 + Math.sin(f * 0.14) * 2.5;
  const mascotTilt = Math.sin(f * 0.1) * 1.8;

  let subContent: React.ReactNode = subtitle;
  if (subtitle && subtitleAccent && subtitle.includes(subtitleAccent)) {
    const idx = subtitle.indexOf(subtitleAccent);
    subContent = (
      <>
        {subtitle.slice(0, idx)}
        <span style={{ color: '#FFFFFF' }}>{subtitleAccent}</span>
        {subtitle.slice(idx + subtitleAccent.length)}
      </>
    );
  }

  return (
    <AbsoluteFill
      style={{
        backgroundColor: V5_THEME.bg,
        fontFamily: V5_THEME.font,
        overflow: 'hidden',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {/* Seamless diagonal drifting brand watermark background */}
      <div
        style={{
          position: 'absolute',
          inset: -320,
          display: 'flex',
          flexDirection: 'column',
          gap: 64,
          transform: `rotate(-16deg) translateX(${-driftX}px)`,
          opacity: 0.095,
          pointerEvents: 'none',
        }}
      >
        {Array.from({ length: 18 }).map((_, r) => (
          <div
            key={r}
            style={{
              display: 'flex',
              whiteSpace: 'nowrap',
              fontSize: 56,
              fontWeight: 900,
              color: '#FFFFFF',
              letterSpacing: 6,
              marginLeft: r % 2 === 1 ? -(tileW / 2) : 0,
            }}
          >
            {Array.from({ length: 12 }).map((__, c) => (
              <span key={c} style={{ display: 'inline-block', width: tileW, flexShrink: 0 }}>
                {brandName}
              </span>
            ))}
          </div>
        ))}
      </div>

      {/* Centered Retro Browser Card (leaves clean short-video top/bottom safe zones) */}
      <div
        style={{
          position: 'relative',
          width: 972,
          marginTop: 18,
          marginBottom: 80,
          backgroundColor: '#FFFFFF',
          borderRadius: 28,
          border: `6px solid ${V5_THEME.border}`,
          boxShadow: '0 32px 84px rgba(0, 0, 0, 0.78)',
          zIndex: 2,
        }}
      >
        {/* Optional voice-reactive peeking mascot on top-left */}
        {mascotSrc && (
          <div
            style={{
              position: 'absolute',
              left: 24,
              top: -158,
              width: 196,
              height: 174,
              overflow: 'hidden',
              pointerEvents: 'none',
              zIndex: 10,
            }}
          >
            <Img
              src={staticFile(mascotSrc)}
              style={{
                height: 238,
                width: 'auto',
                display: 'block',
                transform: `translateY(${10 + mascotBob}px) rotate(${mascotTilt}deg)`,
                transformOrigin: '50% 80%',
                filter: 'drop-shadow(0 6px 10px rgba(0,0,0,0.48))',
              }}
            />
          </div>
        )}

        {/* Browser Window Top Chrome Bar */}
        <div
          style={{
            height: 82,
            backgroundColor: V5_THEME.barBg,
            borderBottom: `5px solid ${V5_THEME.border}`,
            borderRadius: '22px 22px 0 0',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: mascotSrc ? '0 28px 0 226px' : '0 28px',
          }}
        >
          {tabLabel ? (
            <div
              style={{
                padding: '8px 20px',
                borderRadius: 999,
                backgroundColor: '#FFFFFF',
                border: `2.5px solid ${V5_THEME.border}`,
                fontFamily: V5_THEME.font,
                fontSize: 22,
                fontWeight: 900,
                color: V5_THEME.ink,
              }}
            >
              {tabLabel}
            </div>
          ) : (
            <div />
          )}

          <div style={{ display: 'flex', gap: 14 }}>
            <span style={{ width: 28, height: 28, borderRadius: '50%', backgroundColor: '#FF5F56', border: `3.5px solid ${V5_THEME.border}` }} />
            <span style={{ width: 28, height: 28, borderRadius: '50%', backgroundColor: '#FFBD2E', border: `3.5px solid ${V5_THEME.border}` }} />
            <span style={{ width: 28, height: 28, borderRadius: '50%', backgroundColor: '#27C93F', border: `3.5px solid ${V5_THEME.border}` }} />
          </div>
        </div>

        {/* Browser Viewport (960x836 when dockSubtitle=true) */}
        <div
          style={{
            position: 'relative',
            width: '100%',
            height: dockSubtitle ? 836 : 920,
            backgroundColor: '#0C1018',
            overflow: 'hidden',
            borderBottom: dockSubtitle ? 'none' : `5px solid ${V5_THEME.border}`,
          }}
        >
          {children}

          {!dockSubtitle && subtitle && (
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 24,
                display: 'flex',
                justifyContent: 'center',
                pointerEvents: 'none',
                zIndex: 50,
              }}
            >
              <div
                style={{
                  backgroundColor: 'rgba(8, 10, 15, 0.93)',
                  padding: '12px 28px',
                  borderRadius: 12,
                  fontSize: 44,
                  fontWeight: 900,
                  color: V5_THEME.accentBright,
                  letterSpacing: 0.5,
                  boxShadow: '0 10px 26px rgba(0, 0, 0, 0.55)',
                  border: '2px solid rgba(255, 122, 26, 0.35)',
                  whiteSpace: 'nowrap',
                }}
              >
                {subContent}
              </div>
            </div>
          )}
        </div>

        {/* Dedicated Non-Overlapping Subtitle Dock */}
        {dockSubtitle && (
          <div
            style={{
              width: '100%',
              height: 86,
              backgroundColor: '#0A0C12',
              borderTop: '2px solid rgba(255, 122, 26, 0.28)',
              borderBottom: `5px solid ${V5_THEME.border}`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '0 24px',
            }}
          >
            {subtitle && (
              <div
                style={{
                  fontSize: 44,
                  fontWeight: 900,
                  color: V5_THEME.accentBright,
                  letterSpacing: 0.5,
                  whiteSpace: 'nowrap',
                }}
              >
                {subContent}
              </div>
            )}
          </div>
        )}

        {/* Permanent Two-Column Viral Bottom Banner Strip */}
        <div
          style={{
            backgroundColor: '#FFFFFF',
            borderRadius: '0 0 22px 22px',
            padding: '28px 32px 32px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 18,
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 8 }}>
            <div
              style={{
                backgroundColor: accentColor,
                color: V5_THEME.ink,
                fontSize: 54,
                fontWeight: 900,
                lineHeight: 1.14,
                padding: '4px 16px',
                borderRadius: 10,
                letterSpacing: -1,
              }}
            >
              {hookLine1}
            </div>
            <div
              style={{
                color: V5_THEME.ink,
                fontSize: 54,
                fontWeight: 900,
                lineHeight: 1.14,
                paddingLeft: 10,
                letterSpacing: -1,
              }}
            >
              {hookLine2}
            </div>
          </div>

          <div
            style={{
              position: 'relative',
              flexShrink: 0,
              fontSize: 60,
              fontWeight: 900,
              color: V5_THEME.ink,
              letterSpacing: -2,
              padding: '4px 12px',
              zIndex: 1,
            }}
          >
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 8,
                height: 28,
                backgroundColor: accentColor,
                borderRadius: 6,
                transform: 'rotate(-2deg)',
                zIndex: -1,
              }}
            />
            {brandName}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* ── Kinetic Impact Pop Word ── */
export const V5PopWord: React.FC<{
  text: string;
  enterFrame: number;
  exitFrame?: number;
  color?: string;
  fontSize?: number;
  tiltDeg?: number;
  style?: React.CSSProperties;
}> = ({
  text,
  enterFrame,
  exitFrame,
  color = V5_THEME.accent,
  fontSize = 92,
  tiltDeg = -5,
  style,
}) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < enterFrame) return null;
  if (exitFrame !== undefined && f > exitFrame) return null;

  const sp = spring({ frame: f - enterFrame, fps, config: { damping: 12, stiffness: 260, mass: 0.7 } });
  const sc = interpolate(sp, [0, 1], [1.65, 1]);

  return (
    <div
      style={{
        position: 'absolute',
        fontFamily: V5_THEME.font,
        fontSize,
        fontWeight: 900,
        color,
        letterSpacing: -2,
        WebkitTextStroke: '5px #0B0D12',
        paintOrder: 'stroke fill',
        textShadow: '0 10px 0 #0B0D12, 0 18px 34px rgba(0,0,0,0.65)',
        transform: `scale(${sc}) rotate(${tiltDeg}deg)`,
        opacity: Math.min(1, sp * 2),
        pointerEvents: 'none',
        zIndex: 42,
        whiteSpace: 'nowrap',
        ...style,
      }}
    >
      {text}
    </div>
  );
};

/* ── Highlight Callout Box inside Browser Viewport ── */
export const V5HighlightBox: React.FC<{
  enterFrame: number;
  leftPct: number;
  topPct: number;
  widthPct: number;
  heightPct: number;
  color?: string;
}> = ({ enterFrame, leftPct, topPct, widthPct, heightPct, color = V5_THEME.accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < enterFrame) return null;
  const sp = spring({ frame: f - enterFrame, fps, config: { damping: 14, stiffness: 260, mass: 0.7 } });

  return (
    <div
      style={{
        position: 'absolute',
        left: `${leftPct}%`,
        top: `${topPct}%`,
        width: `${widthPct}%`,
        height: `${heightPct}%`,
        borderRadius: 14,
        border: `6px solid ${color}`,
        boxShadow: `0 0 0 4px rgba(11,13,18,0.65), 0 0 28px ${color}88`,
        transform: `scale(${interpolate(sp, [0, 1], [1.14, 1])})`,
        opacity: Math.min(1, sp * 1.8),
        pointerEvents: 'none',
        zIndex: 35,
      }}
    />
  );
};
