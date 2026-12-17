'use client';

import { useRef, useState } from 'react';

type Props = {
    src: string;
    poster: string;
    finaleStartSec?: number;
};

export default function SampleFilmPlayer({ src, poster, finaleStartSec = 31.5 }: Props) {
    const videoRef = useRef<HTMLVideoElement | null>(null);
    const [activeView, setActiveView] = useState<'full' | 'finale'>('full');

    function playFrom(seconds: number, mode: 'full' | 'finale') {
        const el = videoRef.current;
        if (!el) return;
        setActiveView(mode);
        el.currentTime = seconds;
        const playPromise = el.play();
        if (playPromise && typeof playPromise.catch === 'function') {
            playPromise.catch(() => {});
        }
    }

    return (
        <div className="mx-auto w-full max-w-[300px] sm:max-w-[340px] lg:max-w-[360px]">
            <div className="portal overflow-hidden rounded-b-2xl rounded-t-[48px] border border-gold/45 p-2 shadow-[0_24px_80px_rgba(5,10,31,0.75)] sm:rounded-t-[56px] sm:p-2.5">
                <div className="relative overflow-hidden rounded-b-xl rounded-t-[40px] bg-midnight sm:rounded-t-[46px]">
                    <video
                        ref={videoRef}
                        src={src}
                        poster={poster}
                        controls
                        playsInline
                        preload="metadata"
                        className="aspect-[9/16] max-h-[54vh] w-full bg-midnight object-contain sm:max-h-none sm:object-cover"
                        aria-label="Sample personalized Jingle Bells Village Christmas card for Maya and Theo"
                    />
                </div>
            </div>

            <div className="mt-2.5 grid grid-cols-2 gap-2 text-xs">
                <button
                    type="button"
                    onClick={() => playFrom(0, 'full')}
                    className={`inline-flex min-h-[44px] items-center justify-center rounded-full border px-3 font-medium transition ${
                        activeView === 'full'
                            ? 'border-gold-light bg-gold/15 text-gold-light'
                            : 'border-gold/30 text-cream/85 hover:border-gold-light hover:text-gold-light'
                    }`}
                >
                    Watch full 41s film
                </button>
                <button
                    type="button"
                    onClick={() => playFrom(finaleStartSec, 'finale')}
                    className={`inline-flex min-h-[44px] items-center justify-center rounded-full border px-3 font-medium transition ${
                        activeView === 'finale'
                            ? 'border-gold-light bg-gold/15 text-gold-light'
                            : 'border-gold/30 text-cream/85 hover:border-gold-light hover:text-gold-light'
                    }`}
                >
                    Jump to ending card
                </button>
            </div>
            <p className="mt-2 text-center text-xs leading-relaxed text-[#D2C9AF]">
                Sample keepsake for &ldquo;Maya &amp; Theo&rdquo;. Turn sound on for the chimes.
            </p>
        </div>
    );
}
