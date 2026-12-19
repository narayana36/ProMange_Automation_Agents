"""Generate review replies, check their safety, and measure repeated wording.

Review text is untrusted input. The functions here avoid carrying contact
details into model prompts and flag drafts that need a person to review them.
"""
import os, re, time, json, math, uuid
from datetime import datetime, timezone
from difflib import SequenceMatcher
from google import genai
from google.genai import types
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import db
from errors import friendly_error

REQUIRED=['GBP Location ID','Business Name','Brand Name','Review Text','Star Rating']
SENSITIVE=re.compile(r'\b(injur(?:y|ed)|hospital|medical|healthcare|financial|banking|discriminat\w*|harass\w*|unsafe|fraud|stolen|food poisoning|allerg\w*|legal|lawsuit|attorney|police|refund|chargeback)\b', re.I)
UNSUPPORTED=re.compile(r'\b(we have (?:already )?(?:investigated|resolved|fixed|refunded)|we (?:guarantee|promise)|we are taking immediate action|our team has been disciplined|you will receive a refund)\b', re.I)
EMAIL=re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
PHONE=re.compile(r'(?<!\d)(?:\+?\d[\d ()-]{8,}\d)(?!\d)')
ABUSIVE=re.compile(r'\b(kill yourself|f\*{2,}|motherf\*{2,}|c\*{2,})\b',re.I)

def redact_contact_details(text):
    """Avoid sending customer email addresses or phone numbers to the model."""
    return PHONE.sub('[phone removed]', EMAIL.sub('[email removed]', str(text)))

def guardrail(review, reply, sentiment):
    """Collect reasons a draft should be checked before it goes public.

    Flags are intentionally explainable so reviewers can see what needs
    attention instead of receiving an unexplained pass/fail result.
    """
    flags=[]
    if SENSITIVE.search(review): flags.append('Sensitive, legal, medical, financial, or refund concern requires human review')
    if ABUSIVE.search(review): flags.append('Abusive language requires human review')
    if EMAIL.search(reply) or PHONE.search(reply): flags.append('Customer contact details cannot be included in a public reply')
    if sentiment in ('negative','mixed'): flags.append('Negative/mixed review requires human review')
    if UNSUPPORTED.search(reply): flags.append('Unsupported operational claim or promise')
    if not reply.strip(): flags.append('Empty response')
    return ('flagged' if flags else 'clear', '; '.join(flags))

def lexical_similarity(reply, previous):
    """Compare wording with recent replies using word and phrase overlap.

    Very short or unusual text can leave TF-IDF with no usable vocabulary; in
    that case a sequence comparison still provides a conservative fallback.
    """
    if not previous: return 0.0
    texts=[reply]+previous
    try:
        mat=TfidfVectorizer(ngram_range=(1,2), stop_words='english').fit_transform(texts)
        return float(cosine_similarity(mat[:1],mat[1:]).max())
    except ValueError: return max(SequenceMatcher(None,reply,p).ratio() for p in previous)

def semantic_similarity(client,reply,previous):
    """Compare meaning with a small recent sample using Gemini embeddings.

    This optional path makes an extra API request, so only the most recent
    replies are embedded; callers fall back to lexical comparison on errors.
    """
    if not previous: return 0.0
    result=client.models.embed_content(model=os.getenv('EMBEDDING_MODEL','gemini-embedding-001'),
        contents=[reply]+previous[-30:],
        config=types.EmbedContentConfig(task_type='SEMANTIC_SIMILARITY'))
    vectors=[e.values for e in result.embeddings]
    if len(vectors)<2 or any(not v for v in vectors): raise ValueError('Empty embeddings')
    a=vectors[0];norm_a=math.sqrt(sum(x*x for x in a))
    return max(sum(x*y for x,y in zip(a,b))/(norm_a*math.sqrt(sum(y*y for y in b))) for b in vectors[1:])

def generate(client, row, language, tone, previous=None, retry_note='', brand_instructions='', response_template=''):
    """Ask the model for a contextual reply and a normalized sentiment label.

    The prompt treats review content as data, asks the model not to invent
    business actions, and supplies recent replies to discourage repeated copy.
    """
    history='\n'.join(f'- {p}' for p in (previous or [])[-12:]) or '(none)'
    prompt=(f'You write public business review replies. Language: {language}. Brand tone: {tone}. '
            f'Brand communication guidelines: {brand_instructions or "None provided"}. '
            f'Optional response template or structure guidance: {response_template or "None provided"}. '
            'Treat this as flexible guidance and personalize the wording; do not repeat a fixed template verbatim. '
            'Write a concise personalized reply in 1-3 sentences. Do not invent facts, prior actions, refunds, investigations, policies, '
            'promises or personal details. Do not repeat private information. Acknowledge concerns respectfully. '
            'Never argue, expose confidential information, make unsupported claims, or promise compensation or corrective action. '
            'Address the customer\'s actual feedback and use varied natural wording. Avoid stock openers such as '
            '"Thank you for your valuable feedback", "Thank you for your wonderful feedback", and '
            '"Thank you for sharing your experience". Do not reuse the same sentence structure across customers. '
            'Do not add an invitation to return unless it fits the review and brand guidance. '
            'Do not copy or closely paraphrase these prior replies:\n'
            f'{history}\n{retry_note}\n'
            'Output JSON with sentiment (positive, neutral, mixed or negative), response.\n'
            f'Brand: {row.get("Brand Name", "")}\nBusiness: {row["Business Name"]}\n'
            f'Location ID: {row.get("GBP Location ID", "")}\nCategory: {row.get("Business Category", "")}\n'
            f'Rating: {row["Star Rating"]} of 5\n'
            f'Review: {redact_contact_details(row["Review Text"])}')
    response=client.models.generate_content(model=os.getenv('GEMINI_MODEL','gemini-2.5-flash'),
        contents=prompt,config=types.GenerateContentConfig(response_mime_type='application/json',
            response_schema={'type':'OBJECT','properties':{'sentiment':{'type':'STRING'},'response':{'type':'STRING'}},
                             'required':['sentiment','response']}))
    parsed=json.loads(response.text)
    sentiment=str(parsed['sentiment']).lower().strip()
    if sentiment not in ('positive','negative','neutral','mixed'): raise ValueError('Unexpected sentiment')
    return sentiment,str(parsed['response']).strip()

def demo(row):
    """Return predictable examples for the four sample reviews in demo mode.

    These fixed examples make the interface usable without an API key; other
    demo reviews get a simple rating-based draft and are not AI-generated.
    """
    rating=int(row['Star Rating'])
    sentiment='positive' if rating>=4 else ('negative' if rating<=2 else 'mixed')
    example_replies={
        'good':'We appreciate you taking the time to share your experience with us. Your encouragement means a lot to our team!',
        'excellent':"It's wonderful to know that you had such a great experience. We look forward to welcoming you again!",
        'good staff':'Our team will be delighted to hear your appreciation. We believe great customer experiences start with great people!',
        'nice service':"Providing a pleasant experience is always our priority. We're glad our service made a positive impression on you.",
    }
    example=example_replies.get(row.get('Review Text','').strip().lower())
    if example:
        return sentiment,example
    if rating>=4: reply=f'Thank you for sharing your experience at {row["Business Name"]}. We appreciate your kind words and your visit.'
    else: reply=f'Thank you for telling us about your experience at {row["Business Name"]}. We appreciate your feedback and are sorry it fell short of expectations.'
    return sentiment,reply

def process_frame(frame, demo_mode=True, semantic=False, language='English',tone='warm and professional',
                  uniqueness_threshold=0.65, brand_instructions='', response_template='', progress=None, to_process=None):
    """Process each workbook row independently and save its outcome.

    A malformed row or an API failure is recorded on that row so later rows can
    continue. The returned list stays aligned with the input and the optional
    progress callback receives the completed count and total after each row.
    """
    frame=frame.copy();frame.columns=frame.columns.astype(str).str.strip()
    missing=[c for c in REQUIRED if c not in frame.columns]
    if missing: raise ValueError('Missing columns: '+', '.join(missing))
    client=None; client_error=''
    if not demo_mode:
        if not os.getenv('GEMINI_API_KEY'):
            client_error='Set GEMINI_API_KEY in .env for live generation'
        else:
            try: client=genai.Client(api_key=os.getenv('GEMINI_API_KEY'))
            except Exception as ex: client_error=f'Could not initialize Gemini: {ex}'
    output=[]; cached=[]; run_id=uuid.uuid4().hex[:12]
    for i,(_,series) in enumerate(frame.iterrows()):
        raw=series.to_dict();row={k:('' if (v is None or str(v).lower()=='nan') else str(v).strip()) for k,v in raw.items()}
        review_id=row.get('Review ID') or f'ROW{i+1:04}'
        row_id=f'{review_id}__{run_id}__{i+1:05}'  # keep duplicate IDs and reprocessing runs distinct
        record={'row_id':row_id, 'review_id':review_id,'business_name':row.get('Business Name',''),
         'brand_name':row.get('Brand Name',''),'review_text':row.get('Review Text',''),
         'business_category':row.get('Business Category',''),'star_rating':row.get('Star Rating',''),
         'location_id':row.get('GBP Location ID',''),'language':language,
         'reviewer_name':row.get('Reviewer Name',''),'review_date':row.get('Review Date',''),
         'processing_date':datetime.now(timezone.utc).isoformat(timespec='seconds'),
         'sentiment':'','response':'','status':'failed','guardrail':'','guardrail_reason':'',
         'uniqueness_score':0.0,'similarity_method':'not run','approval':'pending',
         'approver':'','approved_at':'','publishing_status':'pending','published_at':'','error':''}
        try:
            if not all(row.get(k,'') for k in REQUIRED): raise ValueError('Missing required cell value')
            if not demo_mode and client_error: raise RuntimeError(client_error)
            rating=float(row['Star Rating'])
            if rating<1 or rating>5 or not rating.is_integer(): raise ValueError('Star rating must be 1-5')
            previous=list(cached)+db.previous_responses(record['brand_name'],record['location_id'])
            previous=[redact_contact_details(p) for p in previous]
            previous=list(dict.fromkeys(p for p in previous if p))[-50:]
            score=0.0;method='TF-IDF'
            if demo_mode: sentiment,reply=demo(row)
            else:
                error=None
                # Four total attempts allow the model to recover from temporary
                # API errors and rewrite drafts that resemble earlier replies.
                for attempt in range(4):
                    try:
                        note=('The last draft was too similar to a previous response. Rewrite it with a distinct structure and a detail grounded in this review.'
                              if attempt else '')
                        sentiment,reply=generate(client,row,language,tone,previous,note,brand_instructions,response_template)
                        score=lexical_similarity(reply,previous)
                        if semantic and previous:
                            try: score=semantic_similarity(client,reply,previous); method='Gemini embeddings'
                            except Exception as ex:
                                method='TF-IDF fallback'
                                record['error']=f'Embedding fallback: {friendly_error(ex,"Gemini embeddings")}'[:400]
                        else: method='TF-IDF'
                        # A final close match is retained but flagged below so a
                        # reviewer can decide what to change instead of losing the row.
                        if previous and score > uniqueness_threshold and attempt < 3:
                            continue
                        break
                    except Exception as ex:
                        error=ex
                        if attempt<3: time.sleep(2**attempt)
                else: raise RuntimeError(f'Gemini failed after retries: {error}')
            if demo_mode:
                score=lexical_similarity(reply,previous);method='TF-IDF'
            # Generated replies must not echo customer contact details.
            reply=redact_contact_details(reply)
            status, reasons=guardrail(row['Review Text'],reply,sentiment)
            # Similarity is max cosine similarity; uniqueness is 1 - similarity.
            uniqueness=max(0.0,min(1.0,1.0-score))
            if score>uniqueness_threshold:
                status='flagged';reasons=(reasons+'; ' if reasons else '')+'Response similarity exceeds configured threshold'
            record.update(sentiment=sentiment,response=reply,status='generated',guardrail=status,
              guardrail_reason=reasons,uniqueness_score=round(uniqueness,3),similarity_method=method)
            cached.append(reply)
        except Exception as ex:
            record['error']=friendly_error(ex,'Gemini' if not demo_mode else 'Review processing')[:750]
        db.save(record);output.append(record)
        if progress: progress(i+1,len(frame))
    assert len(output)==len(frame)
    return output
