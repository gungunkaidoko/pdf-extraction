# PDF Referral Information Extractor

Production-quality Python application using **Streamlit** and **Amazon Bedrock (Nova Pro)** to extract structured information from unstructured UK educational referral PDFs.

## Features

- 📄 **Unstructured PDF Support** — Works with any referral document layout
- 🤖 **LLM-Powered Extraction** — Uses Amazon Nova Pro for semantic understanding
- 📋 **Exact Schema Compliance** — Returns JSON matching the exact API contract
- ✅ **Field Validation** — Date normalization, type coercion, enum validation
- 🎨 **Interactive UI** — Streamlit interface with JSON viewer and field cards
- 📥 **Export to JSON** — Download extracted data directly

## Architecture

```
PDF → pdfplumber (text extraction) → Amazon Bedrock Nova Pro (LLM) → Validator → JSON
```

### Key Design Decisions

- **No hardcoded field names** — LLM discovers fields through synonym/alias mapping
- **Confidence-free schema** — Direct API contract, no metadata wrapper
- **Semantic understanding** — Works across different document formats and wording
- **UUID preservation** — Extracts UUIDs from documents when present
- **Full datetime format** — `receivedAt`/`deadlineReturnAt` with millisecond precision

## Installation

### Prerequisites

- Python 3.10+
- AWS credentials with Bedrock access
- Amazon Nova Pro inference profile enabled in your region

### Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/gungunkaidoko/pdf-extraction.git
   cd pdf-extraction
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure AWS credentials**
   
   Create a `.env` file in the project root:
   ```env
   AWS_ACCESS_KEY_ID=your_access_key_here
   AWS_SECRET_ACCESS_KEY=your_secret_key_here
   AWS_DEFAULT_REGION=ap-south-1
   INFERENCE_PROFILE=arn:aws:bedrock:ap-south-1:ACCOUNT_ID:inference-profile/apac.amazon.nova-pro-v1:0
   ```

   Or use the short inference profile ID:
   ```env
   INFERENCE_PROFILE_ID=apac.amazon.nova-pro-v1:0
   ```

## Usage

### Run the Streamlit App

```bash
streamlit run app.py
```

The app will open at `http://localhost:8501`

### Workflow

1. **Upload a PDF** — Drag and drop or click to browse
2. **Click "Extract Information"** — Processing takes 10–30 seconds
3. **Review Results** — JSON viewer (left) + pretty field cards (right)
4. **Download JSON** — Export the extracted data

### Example Output

```json
{
  "councilId": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "councilReference": "CRM-32423432423",
  "newStudent": {
    "firstName": "Thomas",
    "lastName": "Fletcher",
    "dateOfBirth": "2008-04-12",
    "parent": {
      "name": "Eleanor Fletcher",
      "email": "e.fletcher_proxy@domain.co.uk",
      "phone": "+44 7700 900451"
    }
  },
  "receivedAt": "2026-03-14T00:00:00Z",
  "priority": "MEDIUM"
}
```

## Project Structure

```
pdf-referral-extractor/
├── app.py                          # Streamlit UI
├── requirements.txt                # Python dependencies
├── .env                            # AWS credentials (gitignored)
├── src/
│   ├── extractor.py               # LLM prompt + Bedrock call
│   ├── schema.py                  # ReferralPayload dataclass
│   ├── validator.py               # Post-processing & normalization
│   ├── parser.py                  # UI card formatter
│   ├── utils.py                   # Shared helpers
│   └── services/
│       ├── pdf_service.py         # pdfplumber text extraction
│       └── referral_service.py    # Orchestration pipeline
├── sample_pdfs/                   # Test documents
└── tests/                         # Unit tests
```

## Schema

The extractor returns JSON matching this exact structure:

<details>
<summary>Click to expand full schema</summary>

```json
{
  "councilId": "uuid or null",
  "councilReference": "string or null",
  "councilContactId": "uuid or null",
  "newStudent": {
    "councilId": "uuid or null",
    "capitaId": "string or null",
    "firstName": "string or null",
    "middleName": "string or null",
    "lastName": "string or null",
    "preferredName": "string or null",
    "dateOfBirth": "YYYY-MM-DD or null",
    "gender": "string or null",
    "yearGroup": "string or null",
    "riskNotes": "string or null",
    "parent": {
      "name": "string or null",
      "email": "string or null",
      "phone": "string or null",
      "relationship": "string or null",
      "addressLine": "string or null",
      "postcode": "string or null",
      "notes": "string or null"
    }
  },
  "sdlId": "uuid or null",
  "fundingTierId": "uuid or null",
  "keySubjectId": "uuid or null",
  "priority": "LOW|MEDIUM|HIGH|CRITICAL or null",
  "totalAllocatedHours": "number or null",
  "hourlyCharges": "number or null",
  "keyRequirements": "string or null",
  "growthProfile": "string or null",
  "referralNotes": "string or null",
  "receivedAt": "ISO 8601 datetime or null",
  "deadlineReturnAt": "ISO 8601 datetime or null",
  "additionalFamilyContacts": [
    {
      "name": "string or null",
      "email": "string or null",
      "phone": "string or null",
      "relationship": "string or null",
      "addressLine": "string or null",
      "postcode": "string or null",
      "notes": "string or null"
    }
  ],
  "initialDocuments": [
    {
      "fileName": "string or null",
      "storageKey": "null",
      "contentType": "string or null",
      "sizeBytes": "number or null",
      "expiryDate": "null",
      "documentGroupId": "null"
    }
  ],
  "submitImmediately": "true|false|null"
}
```
</details>

## Key Extraction Rules

### Synonym Mapping

The LLM maps document terminology to schema fields:

- **councilReference** ← Council Ref, CRM Ref, Reference Number, Case Ref
- **capitaId** ← Capita Student ID, Student ID, Capita ID, Pupil ID
- **parent** ← Parent, Guardian, Primary Guardian, Primary Carer, Mother, Father
- **receivedAt** ← Received At, Referral Received, Date Received, Paperwork Arrived
- **deadlineReturnAt** ← Deadline, Response By, Return By, Review Date, Due Date
- ...and 30+ more mappings

### UUID Extraction

If a document explicitly states a UUID (e.g., "Council ID 3fa85f64-5717-4562-b3fc-2c963f66afa6"), the extractor returns it. Otherwise → `null`. Never invents UUIDs.

### Date Handling

- `dateOfBirth` → `YYYY-MM-DD`
- `receivedAt`, `deadlineReturnAt` → `YYYY-MM-DDTHH:MM:SSZ` (full ISO 8601 with milliseconds preserved)
- UK date formats (`14/03/2026`) normalized automatically

### Number Coercion

- `totalAllocatedHours`, `hourlyCharges`, `sizeBytes` → JSON numbers, not strings
- Comma separators removed (`"1,234"` → `1234`)

## Robustness Features

1. **Reading Strategy** — Reads entire document including trailing admin/metadata paragraphs
2. **Whitespace filtering** — Ignores whitespace-only PDF pages
3. **Fallback warnings** — Logs when using hardcoded model ID without env config
4. **Error handling** — Specific exceptions for PDF, config, and LLM errors
5. **MS precision** — Preserves milliseconds in datetime fields

## Development

### Run Tests

```bash
python -m pytest tests/
```

### Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `AWS_ACCESS_KEY_ID` | AWS access key | `AKIAIOSFODNN7EXAMPLE` |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key | `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` |
| `AWS_DEFAULT_REGION` or `AWS_REGION` | AWS region | `ap-south-1` |
| `INFERENCE_PROFILE` | Full Bedrock inference profile ARN | `arn:aws:bedrock:...` |
| `INFERENCE_PROFILE_ID` | Short inference profile ID | `apac.amazon.nova-pro-v1:0` |
| `BEDROCK_MODEL_ID` or `MODEL_ID` | Model ID (legacy) | `amazon.nova-pro-v1:0` |

### Logging

All steps are logged:
```
2026-07-07 12:00:00 [INFO] referral_service: Step 1/3 — extracting PDF text
2026-07-07 12:00:02 [INFO] referral_service: Step 2/3 — calling Bedrock LLM (arn:aws:bedrock:...)
2026-07-07 12:00:25 [INFO] referral_service: Step 3/3 — validating & normalising result
```

## Troubleshooting

### "No text could be extracted from this PDF"

The PDF is likely a scanned image. Use a text-based PDF or apply OCR first.

### "Bedrock API error: ValidationException"

Your region doesn't support Nova Pro on-demand. Use a cross-region inference profile ARN or change `AWS_DEFAULT_REGION`.

### "AWS credentials not found"

Check that your `.env` file exists and contains valid `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.

## License

MIT

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Contact

For questions or issues, open an issue on GitHub.
