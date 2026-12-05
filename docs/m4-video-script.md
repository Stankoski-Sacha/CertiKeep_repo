# M4 demo video — script (about 3 minutes)

Screen recording with voice. Speak slowly; one scene = one idea. Before recording: start the app
(`python app.py`), add the 4 example workers, and have these files ready:
`experiments/scans/specimen-3.png`, `experiments/scans/photo_bgetem_A_1.jpg`, `experiments/scans/real_stm_appointment_letter_FR_DE.pdf`
(the real letter only if the team agrees to show it), and `experiments/RESULTS.md` open in a second tab.

| # | Show on screen | Say |
|---|---|---|
| 1 | Status page (dashboard) | "This is CertiKeep. Construction companies must keep their workers' certificates valid: first aid, forklift, medical fitness. Today they track them by hand. CertiKeep reads the certificate with AI, and a person confirms it." |
| 2 | Upload → `specimen-3.png` | "I upload a certificate. It can be a PDF, a scan or a phone photo." |
| 3 | Review page: scan on the left, fields on the right | "Gemini reads four fields: the worker, the type of certificate, the issue date and the expiry date. The scan stays next to the fields, so I can check each one." |
| 4 | Click Confirm → Status page, worker turns green | "Only after a person confirms does the certificate count as valid. Nothing turns green on the AI's word alone." |
| 5 | Upload `photo_bgetem_A_1.jpg` → review page | "Now a phone photo of a handwritten German forklift licence. The AI reads the name and type correctly, but the date: on paper it says the 4th of March, the AI says the 9th, and it says so with high confidence. In our tests it made this same mistake five times out of five." |
| 6 | Correct the issue date to 04.03.2025 | "That's why the review step exists: I correct the date against the scan. This form also has no expiry date, so it stays in *needs review*, which is a gap we found and describe in our report." |
| 7 | On any review page, type an expiry date before the issue date → error shown | "Impossible dates are blocked in code: an expiry before the issue date can't be confirmed." |
| 8 | (optional) Upload the STM letter → type "other", no dates | "This is a real letter about a medical exam, not a certificate. Our first version read it as a medical certificate. After changing the prompt it is recognised as 'other', with no dates." |
| 9 | Audit page → CSV export | "Every upload, every AI answer, every correction and who confirmed it is recorded here and can be exported." |
| 10 | `RESULTS.md`: before/after table and the per-type table | "We measure accuracy on 16 test documents, field by field. The prompt change took us from 38 to 40 out of 40 on the first set. With the phone photos added, we are at 62 out of 64. The two errors are the handwritten date you just saw." |
| 11 | Costs section of the M4 summary | "Reading one document costs less than a tenth of a cent. For real customers we would use Google's paid tier with EU processing, so certificates are not used to improve Google's products." |
| 12 | Status page | "Next: real certificates from construction companies, and interviews to confirm the price. Thank you." |

Tips:
- Hide the browser bookmarks bar and anything personal; zoom the browser to about 125% so text is readable.
- Record each scene separately if that's easier, and cut them together.
- Gemini sometimes takes a few seconds: cut the waiting out, or say "the AI is reading the document".
- If the AI reads the photo correctly on the day, say so honestly and show the 5/5 result from the tests instead.
