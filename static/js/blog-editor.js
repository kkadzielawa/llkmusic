(function () {
    function getCookie(name) {
        const value = `; ${document.cookie}`;
        const parts = value.split(`; ${name}=`);
        if (parts.length === 2) {
            return parts.pop().split(';').shift();
        }
        return '';
    }

    function createButton(label, title, action) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'llk-editor-button';
        button.textContent = label;
        button.title = title;
        button.addEventListener('click', action);
        return button;
    }

    function uploadMedia(file) {
        const formData = new FormData();
        formData.append('file', file);

        return fetch('/admin/blog/media-upload/', {
            method: 'POST',
            body: formData,
            credentials: 'same-origin',
            headers: {
                'X-CSRFToken': getCookie('csrftoken'),
            },
        }).then((response) => response.json().then((data) => {
            if (!response.ok) {
                throw new Error(data.error || 'Media upload failed.');
            }
            return data;
        }));
    }

    function escapeAttribute(value) {
        return String(value).replace(/[&<>"']/g, (character) => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#039;',
        }[character]));
    }

    const escapeText = escapeAttribute;

    function cleanEditorHtml(editor) {
        const clone = editor.cloneNode(true);
        clone.querySelectorAll('.is-selected-media').forEach((node) => {
            node.classList.remove('is-selected-media');
        });
        clone.querySelectorAll('[contenteditable]').forEach((node) => {
            node.removeAttribute('contenteditable');
        });
        return clone.innerHTML.trim();
    }

    function insertHtml(editor, html) {
        editor.focus();
        document.execCommand('insertHTML', false, html);
    }

    function insertMediaHtml(editor, html) {
        const mediaHtml = [
            html.replace('<figure ', '<figure contenteditable="false" '),
            '<p><br></p>',
        ].join('');
        insertHtml(editor, mediaHtml);
    }

    function getSelectedMedia(editor) {
        const selection = window.getSelection();
        if (!selection || !selection.rangeCount) {
            return null;
        }

        let node = selection.anchorNode;
        if (node && node.nodeType === Node.TEXT_NODE) {
            node = node.parentElement;
        }

        if (!node || !editor.contains(node)) {
            return null;
        }

        const media = node.closest('figure, img, iframe, video, audio');
        if (!media || !editor.contains(media)) {
            return null;
        }

        return media.closest('figure') || media;
    }

    function applyMediaSize(editor, size, fallbackMedia) {
        const media = fallbackMedia || getSelectedMedia(editor);
        if (!media) {
            return;
        }

        media.classList.remove('media-size-small', 'media-size-medium', 'media-size-large', 'media-size-full');
        media.classList.add(`media-size-${size}`);
        syncEditorMedia(editor);
    }

    function syncEditorMedia(editor) {
        editor.dispatchEvent(new Event('input', { bubbles: true }));
    }

    function toYoutubeEmbedUrl(url) {
        let parsed;
        try {
            parsed = new URL(url.trim());
        } catch (_error) {
            return null;
        }

        const host = parsed.hostname.toLowerCase();
        let videoId = '';
        if (host === 'youtu.be') {
            videoId = parsed.pathname.split('/').filter(Boolean)[0] || '';
        } else if (['youtube.com', 'www.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'].includes(host)) {
            if (parsed.pathname === '/watch') {
                videoId = parsed.searchParams.get('v') || '';
            } else {
                const match = parsed.pathname.match(/^\/(?:embed|shorts)\/([a-zA-Z0-9_-]+)$/);
                videoId = match ? match[1] : '';
            }
        }
        if (!/^[a-zA-Z0-9_-]{6,20}$/.test(videoId)) {
            return null;
        }
        return `https://www.youtube-nocookie.com/embed/${videoId}?rel=0`;
    }

    function wrapEmbedUrl(url) {
        if (!url) {
            return '';
        }

        const embedUrl = toYoutubeEmbedUrl(url);
        if (!embedUrl) {
            return '';
        }

        return [
            '<figure class="media-embed media-size-large">',
            `<iframe src="${escapeAttribute(embedUrl)}" title="YouTube video" loading="lazy" `,
            'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" ',
            'referrerpolicy="strict-origin-when-cross-origin" sandbox="allow-scripts allow-same-origin allow-presentation" allowfullscreen></iframe>',
            '</figure>',
        ].join('');
    }

    function insertScore(editor, mode, status) {
        const scoreDefault = '\\title "Original Note Pattern" \\tempo 80 \\track "Piano" \\staff{score} \\tuning piano :4 C4 D4 E4 G4 | A4 G4 E4 D4 |';
        const tabDefault = '\\title "Original Guitar Tab" \\tempo 80 \\track "Guitar" \\staff{tabs} \\tuning (E2 A2 D3 G3 B3 E4) :4 0.6 3.5 2.4 0.5 | 3.5 2.4 0.5 0.6 |';
        const source = window.prompt(
            'Enter alphaTex source. Use pitch names for notation or fret.string values for guitar tablature.',
            mode === 'tab' ? tabDefault : scoreDefault
        );
        if (source === null || !source.trim()) {
            return;
        }
        const caption = window.prompt('Short title for this musical example', mode === 'tab' ? 'Original guitar pattern' : 'Original note pattern');
        if (caption === null) {
            return;
        }
        const explanation = window.prompt('Explain what the learner should notice or practice', 'Play slowly, then increase the tempo while keeping each note even.');
        if (explanation === null) {
            return;
        }

        const html = [
            '<figure class="llk-music-example">',
            `<div class="llk-score-player" data-notation-mode="${mode}">`,
            `<div class="llk-alpha-tab-score" role="img" aria-label="${escapeAttribute(caption || 'Interactive musical example')}"></div>`,
            '<details class="llk-score-source"><summary>Show notation source</summary>',
            `<pre class="llk-alpha-tex">${escapeText(source.trim())}</pre></details>`,
            '<p class="llk-score-status" role="status">Loading interactive notation and playback controls.</p>',
            '</div>',
            `<figcaption><strong>${escapeText(caption || 'Musical example')}</strong><p>${escapeText(explanation)}</p></figcaption>`,
            '</figure>',
        ].join('');
        insertMediaHtml(editor, html);
        status.textContent = 'Musical example inserted. Save the article to preview notation and playback.';
        syncEditorMedia(editor);
    }

    function insertChord(editor, status) {
        const chord = window.prompt('Chord name', 'C');
        if (chord === null) {
            return;
        }
        const fingering = window.prompt('Six strings, from low E to high E. Use x for muted and 0 for open strings.', 'x32010');
        if (fingering === null) {
            return;
        }
        const normalized = fingering.trim().toLowerCase();
        if (!/^[x0-9]{6}$/.test(normalized) || !/^[A-G](?:#|b)?(?:m|maj|min|dim|aug|sus[24]?|add[0-9]+|[0-9]+)*(?:\/[A-G](?:#|b)?)?$/i.test(chord.trim())) {
            status.textContent = 'Enter a chord name and exactly six string positions (for example C and x32010).';
            return;
        }
        insertMediaHtml(editor, `<figure class="guitar-chord" data-chord="${escapeAttribute(chord.trim())}" data-fingering="${normalized}"><figcaption>${escapeText(chord.trim())} guitar chord</figcaption><p class="diagram-fallback">String positions from low E to high E: ${normalized}</p></figure>`);
        syncEditorMedia(editor);
    }

    function insertFretboard(editor, status) {
        const markers = window.prompt('Fret markers as string:fret:label separated by |. Strings are 1 (high E) through 6 (low E).', '6:3:G|5:3:C|4:2:E|3:0:G');
        if (markers === null) {
            return;
        }
        const value = markers.trim();
        if (!/^(?:[1-6]:(?:0|[1-9]|1[0-9]|2[0-4])(?::[A-Za-z0-9#b+-]{1,12})?)(?:\|[1-6]:(?:0|[1-9]|1[0-9]|2[0-4])(?::[A-Za-z0-9#b+-]{1,12})?)*$/.test(value)) {
            status.textContent = 'Use markers such as 6:3:G|5:3:C, with string numbers 1 to 6 and fret numbers 0 to 24.';
            return;
        }
        insertMediaHtml(editor, `<figure class="guitar-fretboard" data-markers="${escapeAttribute(value)}"><figcaption>Guitar fretboard notes</figcaption><p class="diagram-fallback">Fret markers: ${escapeText(value)}</p></figure>`);
        syncEditorMedia(editor);
    }

    function insertCallout(editor, kind) {
        const isPractice = kind === 'practice';
        const title = window.prompt(isPractice ? 'Practice callout title' : 'Music term or theory concept', isPractice ? 'Practice exercise' : 'Musical idea');
        if (title === null) {
            return;
        }
        const body = window.prompt(isPractice ? 'Practice instructions' : 'Definition or explanation');
        if (body === null || !body.trim()) {
            return;
        }
        const tag = isPractice ? 'practice-callout' : 'theory-callout';
        insertMediaHtml(editor, `<aside class="${tag}"><h3>${escapeText(title)}</h3><p>${escapeText(body.trim())}</p></aside>`);
        syncEditorMedia(editor);
    }

    function insertTable(editor, status) {
        const caption = window.prompt('Table caption (optional)', 'Practice table');
        if (caption === null) {
            return;
        }
        const rawHeader = window.prompt('Enter column headings on one line, separated by |.', 'Beat | Count');
        if (rawHeader === null) {
            return;
        }
        const headings = rawHeader.split('|').map((cell) => cell.trim());
        if (headings.length < 1 || headings.length > 8 || headings.some((cell) => !cell)) {
            status.textContent = 'Enter between 1 and 8 nonempty column headings, separated by |.';
            return;
        }

        const rows = [];
        while (rows.length < 30) {
            const rowNumber = rows.length + 1;
            const example = headings.length === 2 && rowNumber === 1 ? '1 | Downbeat' : '';
            const rawRow = window.prompt(
                `Enter row ${rowNumber} with ${headings.length} cells separated by |. Leave blank to finish.`,
                example
            );
            if (rawRow === null || !rawRow.trim()) {
                break;
            }
            const cells = rawRow.split('|').map((cell) => cell.trim());
            if (cells.length !== headings.length) {
                status.textContent = `Row ${rowNumber} needs exactly ${headings.length} cells separated by |.`;
                return;
            }
            rows.push(cells);
        }
        if (!rows.length) {
            status.textContent = 'Add at least one table row before finishing.';
            return;
        }

        const captionHtml = caption.trim() ? `<caption>${escapeText(caption.trim())}</caption>` : '';
        const head = headings.map((cell) => `<th scope="col">${escapeText(cell)}</th>`).join('');
        const body = rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeText(cell)}</td>`).join('')}</tr>`).join('');
        insertMediaHtml(editor, `<div class="responsive-table"><table>${captionHtml}<thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
        status.textContent = 'Responsive table inserted.';
        syncEditorMedia(editor);
    }

    function insertMath(editor) {
        const expression = window.prompt('Enter a TeX expression for inline math or a music-related formula');
        if (expression && expression.trim()) {
            insertHtml(editor, `<span class="math-inline">\\(${escapeText(expression.trim())}\\)</span>`);
            syncEditorMedia(editor);
        }
    }

    function initEditor(textarea) {
        const wrapper = document.createElement('div');
        wrapper.className = 'llk-editor';

        const toolbar = document.createElement('div');
        toolbar.className = 'llk-editor-toolbar';
        toolbar.setAttribute('role', 'toolbar');
        toolbar.setAttribute('aria-label', 'Article content components');

        const editor = document.createElement('div');
        editor.className = 'llk-editor-canvas';
        editor.contentEditable = 'true';
        editor.innerHTML = textarea.value || '<p></p>';
        editor.setAttribute('aria-label', 'Blog post body editor');

        const status = document.createElement('p');
        status.className = 'llk-editor-status';
        status.setAttribute('role', 'status');

        const fileInput = document.createElement('input');
        fileInput.type = 'file';
        fileInput.accept = 'image/png,image/jpeg,image/gif,image/webp,audio/mpeg,audio/ogg,audio/wav,audio/webm,application/pdf';
        fileInput.hidden = true;
        let selectedMedia = null;

        const syncTextarea = () => {
            textarea.value = (
                editor.dataset.mode === 'html' ? editor.textContent : cleanEditorHtml(editor)
            ).trim();
        };

        const exec = (command, value) => {
            editor.focus();
            document.execCommand(command, false, value || null);
            syncTextarea();
        };

        toolbar.append(
            createButton('P', 'Paragraph', () => exec('formatBlock', 'p')),
            createButton('H2', 'Heading 2', () => exec('formatBlock', 'h2')),
            createButton('H3', 'Heading 3', () => exec('formatBlock', 'h3')),
            createButton('B', 'Bold', () => exec('bold')),
            createButton('I', 'Italic', () => exec('italic')),
            createButton('Quote', 'Blockquote', () => exec('formatBlock', 'blockquote')),
            createButton('Bullets', 'Bulleted list', () => exec('insertUnorderedList')),
            createButton('Numbers', 'Numbered list', () => exec('insertOrderedList')),
            createButton('Link', 'Insert link', () => {
                const url = window.prompt('Paste the link URL');
                if (url) {
                    exec('createLink', url);
                }
            }),
            createButton('Image / Audio / PDF', 'Upload an image, audio example, backing track, or PDF exercise', () => fileInput.click()),
            createButton('Score', 'Insert standard notation with playback controls', () => insertScore(editor, 'score', status)),
            createButton('Tablature', 'Insert guitar tablature with playback controls', () => insertScore(editor, 'tab', status)),
            createButton('Chord', 'Insert a guitar chord diagram', () => insertChord(editor, status)),
            createButton('Fretboard', 'Insert guitar fretboard markers', () => insertFretboard(editor, status)),
            createButton('YouTube', 'Embed a YouTube video using privacy-enhanced mode', () => {
                const url = window.prompt('Paste a YouTube watch, shorts, or share URL');
                const embed = wrapEmbedUrl(url);
                if (!embed) {
                    status.textContent = 'Enter a valid YouTube URL to insert a video.';
                    return;
                }
                insertMediaHtml(editor, embed);
                syncTextarea();
            }),
            createButton('Practice', 'Insert a practice instruction callout', () => insertCallout(editor, 'practice')),
            createButton('Theory', 'Insert a music term or theory callout', () => insertCallout(editor, 'theory')),
            createButton('Table', 'Insert a responsive table', () => insertTable(editor, status)),
            createButton('Math', 'Insert a TeX mathematical expression', () => insertMath(editor)),
            createButton('Small', 'Make selected media small', () => applyMediaSize(editor, 'small', selectedMedia)),
            createButton('Medium', 'Make selected media medium', () => applyMediaSize(editor, 'medium', selectedMedia)),
            createButton('Large', 'Make selected media large', () => applyMediaSize(editor, 'large', selectedMedia)),
            createButton('HTML', 'Toggle HTML source', () => {
                const showingHtml = editor.dataset.mode === 'html';
                if (showingHtml) {
                    editor.innerHTML = editor.textContent;
                    editor.dataset.mode = 'visual';
                } else {
                    editor.textContent = editor.innerHTML;
                    editor.dataset.mode = 'html';
                }
                syncTextarea();
            }),
        );

        fileInput.addEventListener('change', () => {
            const file = fileInput.files && fileInput.files[0];
            if (!file) {
                return;
            }

            status.textContent = 'Uploading...';
            uploadMedia(file)
                .then((data) => {
                    if (data.type === 'audio') {
                        const title = window.prompt('Audio caption or exercise name', file.name.replace(/\.[^.]+$/, ''));
                        if (title !== null) {
                            insertMediaHtml(editor, `<figure class="llk-audio-example media-size-large"><audio controls preload="none" src="${escapeAttribute(data.location)}"></audio><figcaption>${escapeText(title)}</figcaption><p><a href="${escapeAttribute(data.download)}" download>Download audio exercise</a></p></figure>`);
                        }
                    } else if (data.type === 'document') {
                        const title = window.prompt('Practice download label', file.name.replace(/\.[^.]+$/, ''));
                        if (title !== null) {
                            insertMediaHtml(editor, `<div class="practice-download"><a href="${escapeAttribute(data.download)}" download>${escapeText(title || 'Download practice exercise (PDF)')}</a></div>`);
                        }
                    } else {
                        const alt = window.prompt('Describe this image for readers using a screen reader', file.name.replace(/\.[^.]+$/, ''));
                        if (alt !== null) {
                            insertMediaHtml(editor, `<figure class="media-size-large"><img src="${escapeAttribute(data.location)}" alt="${escapeAttribute(alt)}"></figure>`);
                        }
                    }
                    status.textContent = 'Uploaded.';
                    syncTextarea();
                })
                .catch((error) => {
                    status.textContent = error.message;
                })
                .finally(() => {
                    fileInput.value = '';
                });
        });

        editor.addEventListener('input', syncTextarea);
        editor.addEventListener('blur', syncTextarea);
        editor.addEventListener('click', (event) => {
            const media = event.target.closest('figure, img, iframe, video, audio');
            if (!media || !editor.contains(media)) {
                return;
            }

            if (selectedMedia) {
                selectedMedia.classList.remove('is-selected-media');
            }
            selectedMedia = media.closest('figure') || media;
            selectedMedia.classList.add('is-selected-media');
        });

        const form = textarea.closest('form');
        if (form) {
            form.addEventListener('submit', syncTextarea);
        }

        textarea.classList.add('llk-editor-source');
        textarea.hidden = true;
        wrapper.append(toolbar, editor, status, fileInput);
        textarea.parentNode.insertBefore(wrapper, textarea.nextSibling);
    }

    function initEditors() {
        document.querySelectorAll('textarea.rich-blog-editor').forEach(initEditor);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initEditors);
    } else {
        initEditors();
    }
}());
