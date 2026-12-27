(function () {
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const ALPHATAB_SCRIPT = 'https://cdn.jsdelivr.net/npm/@coderline/alphatab@1.9.0/dist/alphaTab.min.js';
    const ALPHATAB_SOUNDFONT = 'https://cdn.jsdelivr.net/npm/@coderline/alphatab@1.9.0/dist/soundfont/sonivox.sf2';

    function svgElement(name, attributes) {
        const element = document.createElementNS(SVG_NS, name);
        Object.entries(attributes || {}).forEach(([key, value]) => element.setAttribute(key, String(value)));
        return element;
    }

    function addText(svg, text, x, y, className) {
        const node = svgElement('text', { x, y, class: className || '' });
        node.textContent = text;
        svg.appendChild(node);
        return node;
    }

    function renderChord(figure) {
        const chord = figure.dataset.chord || 'Guitar chord';
        const fingering = (figure.dataset.fingering || '').toLowerCase();
        if (!/^[x0-9]{6}$/.test(fingering)) {
            return;
        }

        const svg = svgElement('svg', {
            viewBox: '0 0 260 220',
            class: 'guitar-diagram-svg guitar-chord-svg',
            role: 'img',
            'aria-label': `${chord} chord diagram; strings from low E to high E are ${fingering.split('').map((value) => value === 'x' ? 'muted' : value === '0' ? 'open' : `fret ${value}`).join(', ')}`,
        });
        const left = 54;
        const top = 40;
        const stringGap = 31;
        const fretGap = 28;
        const positiveFrets = fingering.split('').map(Number).filter((value) => value > 0);
        const firstFret = positiveFrets.length && Math.min(...positiveFrets) > 5 ? Math.min(...positiveFrets) : 1;
        const lastFret = Math.max(firstFret + 4, ...positiveFrets);
        for (let stringIndex = 0; stringIndex < 6; stringIndex += 1) {
            const x = left + stringIndex * stringGap;
            svg.appendChild(svgElement('line', { x1: x, y1: top, x2: x, y2: top + 5 * fretGap, class: 'guitar-diagram-string' }));
            const position = fingering[stringIndex];
            if (position === 'x') {
                addText(svg, '×', x, top - 12, 'guitar-diagram-muted');
            } else if (position === '0') {
                svg.appendChild(svgElement('circle', { cx: x, cy: top - 16, r: 5, class: 'guitar-diagram-open' }));
            } else {
                const fret = Number(position);
                const y = top + ((fret - firstFret) + 0.5) * fretGap;
                svg.appendChild(svgElement('circle', { cx: x, cy: y, r: 9, class: 'guitar-diagram-dot' }));
            }
        }
        for (let fret = 0; fret <= 5; fret += 1) {
            const y = top + fret * fretGap;
            svg.appendChild(svgElement('line', { x1: left, y1: y, x2: left + 5 * stringGap, y2: y, class: fret === 0 && firstFret === 1 ? 'guitar-diagram-nut' : 'guitar-diagram-fret' }));
            if (firstFret > 1 && fret < 5) {
                addText(svg, String(firstFret + fret), left - 25, y + 18, 'guitar-diagram-fret-number');
            }
        }
        addText(svg, 'Low E', left - 10, top + 5 * fretGap + 24, 'guitar-diagram-string-label');
        addText(svg, 'High E', left + 5 * stringGap - 22, top + 5 * fretGap + 24, 'guitar-diagram-string-label');
        figure.insertBefore(svg, figure.querySelector('.diagram-fallback'));
        const fallback = figure.querySelector('.diagram-fallback');
        if (fallback) fallback.hidden = true;
    }

    function parseMarkers(value) {
        return value.split('|').map((part) => {
            const [string, fret, label = ''] = part.split(':');
            return { string: Number(string), fret: Number(fret), label };
        });
    }

    function renderFretboard(figure) {
        const markers = parseMarkers(figure.dataset.markers || '');
        if (!markers.length || markers.some((marker) => marker.string < 1 || marker.string > 6 || marker.fret < 0 || marker.fret > 24)) {
            return;
        }
        const positiveFrets = markers.map((marker) => marker.fret).filter((fret) => fret > 0);
        const firstFret = positiveFrets.length && Math.min(...positiveFrets) > 5 ? Math.min(...positiveFrets) : 0;
        const lastFret = firstFret + 5;
        const svg = svgElement('svg', {
            viewBox: '0 0 360 220',
            class: 'guitar-diagram-svg guitar-fretboard-svg',
            role: 'img',
            'aria-label': `Guitar fretboard markers: ${markers.map((marker) => `string ${marker.string}, fret ${marker.fret}${marker.label ? `, ${marker.label}` : ''}`).join('; ')}`,
        });
        const left = 48;
        const top = 26;
        const stringGap = 28;
        const fretGap = 34;
        for (let string = 1; string <= 6; string += 1) {
            const y = top + (string - 1) * stringGap;
            svg.appendChild(svgElement('line', { x1: left, y1: y, x2: left + 5 * fretGap, y2: y, class: 'guitar-diagram-string' }));
            addText(svg, String(string), left - 24, y + 4, 'guitar-diagram-fret-number');
        }
        for (let fret = 0; fret <= 5; fret += 1) {
            const x = left + fret * fretGap;
            svg.appendChild(svgElement('line', { x1: x, y1: top, x2: x, y2: top + 5 * stringGap, class: fret === 0 && firstFret === 0 ? 'guitar-diagram-nut' : 'guitar-diagram-fret' }));
            if (fret < 5) {
                addText(svg, String(firstFret + fret + (firstFret === 0 ? 1 : 0)), x + 17, top + 5 * stringGap + 19, 'guitar-diagram-fret-number');
            }
        }
        markers.forEach((marker) => {
            if (marker.fret < firstFret || marker.fret > lastFret) return;
            const x = left + ((marker.fret - firstFret) + 0.5) * fretGap;
            const y = top + (marker.string - 1) * stringGap;
            svg.appendChild(svgElement('circle', { cx: x, cy: y, r: 10, class: 'guitar-diagram-dot' }));
            if (marker.label) addText(svg, marker.label, x, y + 4, 'guitar-diagram-dot-label');
        });
        figure.insertBefore(svg, figure.querySelector('.diagram-fallback'));
        const fallback = figure.querySelector('.diagram-fallback');
        if (fallback) fallback.hidden = true;
    }

    function makeButton(label, className, onClick) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = className;
        button.textContent = label;
        button.addEventListener('click', onClick);
        return button;
    }

    function renderScore(component) {
        const score = component.querySelector('.llk-alpha-tab-score');
        const source = component.querySelector('.llk-alpha-tex');
        const status = component.querySelector('.llk-score-status');
        if (!score || !source) return;
        if (!window.alphaTab || !window.alphaTab.AlphaTabApi) {
            status.textContent = 'Interactive notation could not load. Open “Show notation source” to view the exercise text.';
            return;
        }

        const controls = document.createElement('div');
        controls.className = 'llk-score-controls';
        controls.setAttribute('role', 'group');
        controls.setAttribute('aria-label', 'Musical example playback controls');
        const play = makeButton('Play', 'llk-score-control', () => api.playPause());
        play.disabled = true;
        const stop = makeButton('Stop', 'llk-score-control', () => api.stop());
        stop.disabled = true;

        const speedLabel = document.createElement('label');
        speedLabel.className = 'llk-score-speed-label';
        speedLabel.append(document.createTextNode('Playback speed '));
        const speed = document.createElement('select');
        speed.setAttribute('aria-label', 'Playback speed');
        [['0.5', '0.5×'], ['0.75', '0.75×'], ['1', '1×'], ['1.25', '1.25×'], ['1.5', '1.5×']].forEach(([value, label]) => {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            speed.appendChild(option);
        });
        speed.addEventListener('change', () => { api.playbackSpeed = Number(speed.value); });
        speedLabel.appendChild(speed);

        const loopLabel = document.createElement('label');
        loopLabel.className = 'llk-score-loop-label';
        const loop = document.createElement('input');
        loop.type = 'checkbox';
        loop.addEventListener('change', () => { api.isLooping = loop.checked; });
        loopLabel.append(loop, document.createTextNode(' Loop example'));
        controls.append(play, stop, speedLabel, loopLabel);
        component.insertBefore(controls, component.querySelector('.llk-score-source'));

        let api;
        try {
            api = new window.alphaTab.AlphaTabApi(score, {
                core: { scriptFile: ALPHATAB_SCRIPT },
                player: {
                    enablePlayer: true,
                    enableCursor: true,
                    soundFont: ALPHATAB_SOUNDFONT,
                },
            });
            api.playerReady.on(() => {
                play.disabled = false;
                stop.disabled = false;
                status.textContent = 'Notation and playback are ready.';
            });
            api.renderFinished.on(() => {
                if (status.textContent.startsWith('Loading')) {
                    status.textContent = 'Notation rendered. Preparing audio playback controls.';
                }
            });
            api.error.on(() => {
                play.disabled = true;
                stop.disabled = true;
                status.textContent = 'Notation or playback could not load. Open “Show notation source” to inspect the exercise text.';
            });
            api.playerStateChanged.on((event) => {
                play.textContent = event.state === window.alphaTab.synth.PlayerState.Playing ? 'Pause' : 'Play';
            });
            api.tex(source.textContent.trim());
        } catch (_error) {
            status.textContent = 'Notation could not be rendered. Open “Show notation source” to inspect the exercise text.';
        }
    }

    function initialize() {
        document.querySelectorAll('figure.guitar-chord').forEach(renderChord);
        document.querySelectorAll('figure.guitar-fretboard').forEach(renderFretboard);
        document.querySelectorAll('.llk-score-player').forEach(renderScore);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initialize);
    } else {
        initialize();
    }
}());
