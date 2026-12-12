# Shutterstock Contributor Policy & Technical Requirements

Authoritative, sourced summary of Shutterstock's contributor rules that
`core/compliance/shutterstock_rules.py` enforces. Re-verify the source
URLs periodically as Shutterstock updates its contributor policies.

**Last verified:** 2026-12-12

## Official Sources

- AI-generated content policy:
  `https://support.submit.shutterstock.com/s/article/Does-Shutterstock-accept-AI-generated-content`
- Technical requirements for images:
  `https://support.submit.shutterstock.com/s/article/Technical-Requirements-for-Images`
- Bulk metadata CSV upload:
  `https://support.submit.shutterstock.com/s/article/How-do-I-upload-metadata-using-a-CSV-file`
- Contributor Terms of Service:
  `https://submit.shutterstock.com/legal/terms`

## 1. AI-Generated Content Policy (Hard Gate)

- **External / third-party AI-generated content is PROHIBITED** for
  contributor submissions (Midjourney, DALL-E, Stable Diffusion, Adobe
  Firefly, Google Imagen, Flux, etc.).
- **Why:** Shutterstock Contributor Terms (Sections 13d and 13f) require
  contributors to legally prove copyright ownership of all submitted
  assets. Repeatedly uploading prohibited AI content can result in
  rejection ("Unlicensable Content") and account suspension or
  termination.
- **Pipeline enforcement:** `core/compliance/shutterstock_rules.py`
  hard-blocks any submission with `is_ai_generated=true` and
  `role=original_submission`. AI images in this skill may only ever be
  used locally as `role=ai_preview` (internal moodboard / shot-list
  reference).

## 2. Technical Requirements (Photos / Raster Images)

- **Format:** JPEG (recommended) or TIFF. RAW files (CR2, NEF, DNG) are
  not accepted.
- **Color profile:** `sRGB`.
- **Minimum resolution:** **4.0 megapixels** (width × height ≥
  4,000,000 pixels). Never upscale low-resolution images to meet 4 MP.
- **Maximum file size:** **50 MB** for JPEG web uploads.

## 3. Metadata & CSV Requirements

- **Description (Title):** 5–200 characters. Must be a natural,
  grammatically correct descriptive sentence (what/who/where/action). No
  keyword stuffing, no brand/trademark names (for commercial content),
  no AI-generator phrases.
- **Keywords:** **7 to 50** comma-separated keywords, ordered by
  relevance (most important first). No duplicates or spam tags.
- **Categories:** **1 or 2** official Shutterstock categories from:
  `Abstract`, `Animals/Wildlife`, `Arts`, `Backgrounds/Textures`,
  `Beauty/Fashion`, `Buildings/Landmarks`, `Business/Finance`,
  `Celebrities`, `Education`, `Food and Drink`, `Healthcare/Medical`,
  `Holidays`, `Industrial`, `Interiors`, `Miscellaneous`, `Nature`,
  `Objects`, `Parks/Outdoor`, `People`, `Religion`, `Science`,
  `Signs/Symbols`, `Sports/Recreation`, `Technology`, `Transportation`,
  `Vintage`.
- **Bulk CSV format (UTF-8):**
  `Filename,Description,Keywords,Categories,Editorial,Mature content,Illustration`
  - Upload asset files first (web uploader or FTPS) so they appear under
    **Unsubmitted** (`submit.shutterstock.com/portfolio/not_submitted`),
    then upload the CSV via the portal's **CSV** button.

## 4. Releases & Editorial

- **Model release:** Required for any commercial submission depicting an
  identifiable person.
- **Property release:** Required for any commercial submission depicting
  recognizable private property, trademarked buildings, or protected
  artworks.
- **Editorial:** Content marked `Editorial=yes` does not require
  commercial model/property releases, but must be authentic, unmodified
  newsworthy/editorial photography with an editorial caption.
