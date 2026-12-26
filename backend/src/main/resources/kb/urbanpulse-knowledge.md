# UrbanPulse Smart City Knowledge Base

## What is UrbanPulse
UrbanPulse is an AI-powered Intelligent Smart City Management System (Inter-Departmental Data Interoperability OS) that connects municipal divisions—Road, Water, Electricity, Drainage, and Waste Management—with citizen grievance services and AI decision support.
Key platform capabilities:
- Citizen Grievance Portal with photo/video upload, English/Tamil voice-to-text transcription, NLP auto-classification, and AI media verification.
- AI Conflict Interceptor using XGBoost models to predict overlapping construction projects across departments.
- Project Priority Scoring, Resource Optimization, and SHAP explainability.
- GIS Spatial Map, DBSCAN Complaint Hotspot Clustering, and Weather Risk Evaluation.
- Executive Analytics with downloadable Excel and PDF reports.

Tamil Summary (UrbanPulse என்றால் என்ன):
UrbanPulse என்பது சாலை, குடிநீர், மின்சாரம், வடிகால் மற்றும் திடக்கழிவு மேலாண்மை துறைகளை இணைக்கும் AI அடிப்படையிலான ஸ்மார்ட் சிட்டி மேலாண்மை தளம் ஆகும். புகார் பதிவு, குரல் உள்ளீடு (ஆங்கிலம்/தமிழ்), திட்ட முரண்பாடு கண்டறிதல், GIS வரைபடம் மற்றும் வானிலை அபாய மதிப்பீடு ஆகிய சேவைகளை வழங்குகிறது.

## How to Register a Complaint
Citizens can register a civic complaint after signing in to the Citizen Portal (/citizen):
1. Click Sign In (/login), select **Citizen Portal**, and either log in or register a new account (requires Name, Email, Password of at least 6 characters, and a 10-digit Indian mobile number starting with 6-9).
2. In the Citizen Portal, fill out the complaint form with Category, Zone (Zone 1 to Zone 7), Address, and Description.
3. Optional: Use the **Voice Input** button to record audio in English or Tamil; UrbanPulse transcribes it and suggests the complaint category automatically.
4. Optional: Attach a photo or video of the issue and pin the location on the map.
5. Submit the complaint to receive a Complaint ID for real-time tracking.

Tamil Summary (புகார் பதிவு செய்வது எப்படி):
1. Sign In (/login) பக்கத்தில் **Citizen Portal** தேர்வு செய்து உள்நுழையவும் அல்லது புதிய கணக்கு பதிவு செய்யவும்.
2. Citizen Portal (/citizen) இல் புகார் வகை (Category), மண்டலம் (Zone 1–7), முகவரி மற்றும் விளக்கத்தை உள்ளிடவும்.
3. விருப்பத்திற்கு ஏற்ப குரல் பதிவு (Voice Input — ஆங்கிலம்/தமிழ்) அல்லது புகைப்படம்/வீடியோ இணைத்து இடத்தைக் குறிக்கவும்.
4. சமர்ப்பித்தவுடன் உங்கள் புகார் எண் (Complaint ID) வழங்கப்படும்.

## Complaint Categories and Department Mapping
UrbanPulse uses 5 verified citizen complaint categories mapped to municipal divisions:
- **Road Damage** (damaged roads, potholes, highway/sidewalk/footpath issues): Handled by the **Road** department.
- **Water Leakage** (water leakage, pipeline burst, water supply issues): Handled by the **Water** department.
- **Street Light Failure** (broken streetlights, street lighting outage): Handled by the **Electricity** department (Street Lighting unit).
- **Garbage Issue** (garbage collection, missed pickup, sanitation, illegal dumping): Handled by the **Waste Management** division.
- **Drainage Problem** (sewer overflow, catch basin/stormwater blockage, flooding): Handled by the **Drainage** department.

Note: General electricity billing/power-cut complaints, government certificates, public health clinics, bus transit, and welfare schemes are outside these 5 infrastructure complaint categories.

Tamil Mapping (துறை வழிகாட்டி):
- **Road Damage** — சாலை சேதம் / குழிகள் / நடைபாதை -> சாலைத் துறை (Road Department)
- **Water Leakage** — குடிநீர் கசிவு / குழாய் உடைப்பு -> குடிநீர் துறை (Water Department)
- **Street Light Failure** — தெருவிளக்கு பழுது -> மின்சாரத் துறை (Electricity Department)
- **Garbage Issue** — குப்பை / தூய்மை / குப்பை சேகரிப்பு -> திடக்கழிவு மேலாண்மை (Waste Management)
- **Drainage Problem** — கழிவுநீர் / வடிகால் அடைப்பு / வெள்ளம் -> வடிகால் துறை (Drainage Department)

## Checking Complaint Status and Progress Stages
Citizens can check their own complaint status anytime via the Citizen Portal (/citizen) or by asking the UrbanPulse AI Assistant (e.g., "Check my complaint status" or "Where is complaint #12?").
Complaint lifecycle stages:
- **SUBMITTED**: Complaint is recorded in the system and awaiting initial department review.
- **UNDER_REVIEW**: Department staff are reviewing the complaint details and attached media.
- **ASSIGNED**: A field officer has been assigned to resolve the issue.
- **IN_PROGRESS**: Field repair work is actively underway.
- **RESOLVED**: The issue has been completed and closed.

Tamil Summary (புகார் நிலை மற்றும் படிகள்):
உங்கள் புகார் நிலையை Citizen Portal (/citizen) அல்லது இந்த AI உதவியாளரிடம் ("என் புகார் நிலை என்ன?" அல்லது "complaint #12") கேட்கலாம்.
- **SUBMITTED**: புகார் பதிவு செய்யப்பட்டு ஆரம்ப பரிசீலனைக்காக உள்ளது.
- **UNDER_REVIEW**: துறை அதிகாரிகள் புகார் விவரங்களை ஆய்வு செய்கின்றனர்.
- **ASSIGNED**: கள அதிகாரி நியமிக்கப்பட்டுள்ளார்.
- **IN_PROGRESS**: சரிசெய்யும் பணி நடைபெற்று வருகிறது.
- **RESOLVED**: புகார் தீர்க்கப்பட்டு முடிக்கப்பட்டுள்ளது.

## Frequently Asked Questions
- **Can I report a complaint using my voice?** Yes. The Citizen Portal supports voice recording in English and Tamil with automatic transcription and NLP category suggestion.
- **Can I see another citizen's complaints?** No. UrbanPulse enforces JWT authentication and role-based access control—citizens can only view complaints registered under their own account.
- **How do officers manage overlapping construction works?** Department Officers and Admins can submit projects and run AI Conflict Detection, Priority Prediction, SHAP explainability, GIS hotspot analysis, and Weather Risk evaluation.
- **Can reports be downloaded?** Authorized officers and admins can export Excel reports and PDF summaries. Citizens can download PDF receipts for their own complaints.

Tamil Summary (அடிக்கடி கேட்கப்படும் கேள்விகள்):
- **குரல் மூலம் புகார் பதிவு செய்யலாமா?** ஆம், ஆங்கிலம் மற்றும் தமிழில் குரல் பதிவு செய்து புகார் வகையைத் தானாகப் பரிந்துரைக்க முடியும்.
- **மற்றவர்களின் புகார்களைப் பார்க்க முடியுமா?** முடியாது. JWT பாதுகாப்பு காரணமாக குடிமக்கள் தங்கள் கணக்கின் புகார்களை மட்டுமே பார்க்க முடியும்.

## Roles and Access Guidelines
- **CITIZEN**: Can register complaints, upload voice/media, view only their own complaints, check public alerts and weather, and view high-level city counts.
- **DEPARTMENT_OFFICER**: Requires an official Employee ID (Emp ID) at registration. Can manage department projects, review assigned complaints, run AI conflict/priority predictions, inspect GIS maps, and evaluate weather risks.
- **ADMIN**: Requires an Admin Clearance Code / Emp ID. Has city-wide oversight, project sanctioning/approval (Approve/Reject), user/role management, and audit log exports.

## Municipal Contact Information and SLAs
[Template — Administrator Action Required: UrbanPulse does not yet have verified local helpline numbers, emergency contact emails, ward office addresses, office hours, or official SLA resolution timelines configured. Please populate verified official municipal details here before publishing citizen-facing contact answers.]
