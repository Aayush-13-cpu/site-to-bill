// Field labels in Nepali and English (PRD §2). English text is the key, so a missing translation falls back to English.
// Wording needs a check by a native-speaking site engineer (PROGRESS_B.md).
const ne: Record<string, string> = {
  'Daily report': 'दैनिक प्रतिवेदन', 'Request material': 'सामग्री माग', Home: 'गृह', Report: 'प्रतिवेदन', Requests: 'मागहरू', More: 'थप',
  Approvals: 'स्वीकृति', "Today's progress": 'आजको प्रगति', 'Materials on site': 'साइटमा सामग्री', 'Machines today': 'आजका मेसिन',
  'Needs attention': 'ध्यान दिनुहोस्', Work: 'काम', Labour: 'कामदार', Machines: 'मेसिन', Photos: 'फोटो', Weather: 'मौसम',
  Clear: 'सफा', Cloudy: 'बादल', Rain: 'वर्षा', Done: 'भएको', 'Save draft': 'मस्यौदा राख्नुहोस्', 'Create issue request': 'निकासी माग गर्नुहोस्',
  'Suggested materials from this work': 'यो कामका लागि सामग्री', 'For work item': 'कामको नाम', 'Needed by': 'कहिलेसम्म', Priority: 'प्राथमिकता',
  Normal: 'साधारण', Urgent: 'जरुरी', 'Add another item': 'अर्को सामग्री थप्नुहोस्', 'Note for approver (optional)': 'स्वीकृत गर्नेलाई टिप्पणी',
  'Send for approval': 'स्वीकृतिका लागि पठाउनुहोस्', 'Send report': 'प्रतिवेदन पठाउनुहोस्', Quantity: 'परिमाण', Location: 'स्थान', Trade: 'सीप',
  Worker: 'कामदार', Workers: 'कामदार संख्या', Overtime: 'ओभरटाइम', Delays: 'ढिलाइ', Cause: 'कारण', Remarks: 'कैफियत', Approve: 'स्वीकृत', Reject: 'अस्वीकृत',
  Language: 'भाषा', Project: 'आयोजना', Material: 'सामग्री', Synced: 'पठाइयो', 'Offline · will sync': 'अफलाइन · पछि जान्छ',
  'Choose…': 'छान्नुहोस्…', 'Incomplete – not sent yet': 'अपूरो – पठाइएको छैन', Sent: 'पठाइयो', 'On phone': 'फोनमा', Date: 'मिति', Cancel: 'रद्द गर्नुहोस्',
  'Log in': 'लग इन', 'Log out': 'लग आउट', 'Syncing…': 'पठाउँदै…', 'Waiting to send': 'पठाउन बाँकी', 'Waiting to sync': 'पठाउन बाँकी', Next: 'अर्को',
  Check: 'जाँच्नुहोस्', Open: 'खोल्नुहोस्', Remove: 'हटाउनुहोस्', Draft: 'मस्यौदा', 'Planned today': 'आजको योजना', 'Add other work': 'अर्को काम थप्नुहोस्',
  'Add a delay': 'ढिलाइ थप्नुहोस्', 'Hours lost': 'गुमेका घण्टा', 'What happened': 'के भयो', 'Gang / Mistri': 'समूह / मिस्त्री', 'Hours each': 'प्रतिव्यक्ति घण्टा',
  'Add workers': 'कामदार थप्नुहोस्', Machine: 'मेसिन', Worked: 'चलेको', Idle: 'खाली', Fuel: 'इन्धन',
  'Why idle or broken (optional)': 'किन खाली वा बिग्रियो (ऐच्छिक)', 'Add a machine': 'मेसिन थप्नुहोस्', 'Materials used': 'प्रयोग भएको सामग्री',
  'Add a material': 'सामग्री थप्नुहोस्', 'Take or add photos': 'फोटो खिच्नुहोस् वा थप्नुहोस्', 'Draft in office': 'कार्यालयमा मस्यौदा', Waiting: 'पर्खँदै',
  Approved: 'स्वीकृत भयो', Rejected: 'अस्वीकृत भयो', 'Correct it': 'सच्याउनुहोस्', 'Yes, remove': 'हो, हटाउनुहोस्', 'Delete?': 'हटाउने?', 'Will send': 'पठाइनेछ',
  'No material requests yet.': 'अहिलेसम्म सामग्री माग छैन।', 'Issue request': 'निकासी माग', Items: 'सामग्रीहरू', 'Needs PO': 'खरिद गर्नुपर्ने',
  'From crusher': 'क्रसरबाट', 'Crusher + PO': 'क्रसर + खरिद', 'From store': 'स्टोरबाट', Split: 'बाँडिएको', 'How this will be routed': 'यो कहाँबाट आउँछ',
  'Material request': 'सामग्री माग', 'Vendor bill payment': 'बिल भुक्तानी', 'Estimated cost': 'अनुमानित लागत', Amount: 'रकम', 'No price yet': 'मूल्य छैन',
  'Budget left': 'बाँकी बजेट', 'Not set': 'तोकिएको छैन', Quotes: 'कोटेसन', 'Why not?': 'किन अस्वीकृत?',
  'Nothing is waiting for you.': 'तपाईंका लागि केही बाँकी छैन।', 'waiting for your approval': 'तपाईंको स्वीकृति पर्खँदै', 'Project manager': 'आयोजना प्रबन्धक',
  'Site engineer': 'साइट इन्जिनियर', Supervisor: 'सुपरभाइजर', 'Enter a site expense': 'साइट खर्च राख्नुहोस्', 'Open the store': 'स्टोर खोल्नुहोस्',
  'Crusher manager': 'क्रसर प्रबन्धक', Crusher: 'क्रसर',
  'In the yard': 'यार्डमा', 'Made today': 'आज उत्पादन', 'Sent today': 'आज पठाएको', 'To collect': 'उठाउन बाँकी',
  Sending: 'पठाउने', 'Send and update now': 'अहिले पठाउनुहोस्', 'Site expense': 'साइट खर्च', 'Cash paid': 'नगद भुक्तानी', 'Bill received': 'बिल प्राप्त',
  Advance: 'पेश्की', 'What for': 'केका लागि', 'Or a site overhead': 'वा साइटको साझा खर्च', 'Send to finance': 'लेखामा पठाउनुहोस्', Store: 'स्टोर',
  'Receive material': 'सामग्री प्राप्त', 'Issue material': 'सामग्री निकासी', Stock: 'मौज्दात', Transfer: 'स्थानान्तरण', Count: 'गणना',
  'Stock count': 'मौज्दात गणना', 'Received today': 'आज प्राप्त', 'Issued today': 'आज निकासी', 'Nothing needs attention.': 'ध्यान दिनुपर्ने केही छैन।',
  'Send again': 'फेरि पठाउनुहोस्', Discard: 'हटाउनुहोस्', Low: 'कम', 'Due today': 'आज आउने', Ready: 'तयार', Fix: 'सच्याउनुहोस्', 'Sync now': 'अहिले पठाउनुहोस्',
  'Daily site log': 'दैनिक प्रतिवेदन', 'Purchase order': 'खरिद आदेश', 'Quantity received': 'प्राप्त परिमाण', 'Vehicle no.': 'गाडी नं.', 'Challan no.': 'चलान नं.',
  Condition: 'अवस्था', Good: 'ठीक', Damaged: 'बिग्रिएको', Short: 'कम', 'Take photo of challan': 'चलानको फोटो खिच्नुहोस्',
  'Retake photo of challan': 'चलानको फोटो फेरि खिच्नुहोस्', 'Note (optional)': 'टिप्पणी (ऐच्छिक)', 'Confirm receipt': 'प्राप्ति पक्का गर्नुहोस्',
  'Save as draft': 'मस्यौदा राख्नुहोस्', 'No plan': 'योजना छैन', 'Within plan': 'योजनाभित्र', 'Exceeds plan': 'योजनाभन्दा बढी', 'BOQ allowance': 'BOQ अनुसार',
  'Issued so far': 'अहिलेसम्म निकासी', 'after this': 'यसपछि', 'Left in store after this': 'यसपछि स्टोरमा बाँकी', 'Frequent items': 'धेरै प्रयोग हुने',
  'Other material…': 'अन्य सामग्री…', 'Issue to work item': 'कुन कामका लागि', 'Quantity issued': 'निकासी परिमाण', 'Received by': 'बुझ्ने व्यक्ति',
  'Confirm issue': 'निकासी पक्का गर्नुहोस्', 'In stock': 'मौज्दात', 'Arriving here': 'यहाँ आउँदै', 'Send to another store': 'अर्को स्टोरमा पठाउनुहोस्',
  'To store': 'कुन स्टोरमा', 'Quantity sent': 'पठाएको परिमाण', 'Confirm received': 'प्राप्त भयो', Dispatch: 'पठाउनुहोस्', Counted: 'गनिएको',
  'Add to count': 'गणनामा थप्नुहोस्', 'Submit count': 'गणना पठाउनुहोस्',
  'New': 'नयाँ', 'Search': 'खोज्नुहोस्', 'Loading…': 'खुल्दैछ…', 'Nothing here yet.': 'अहिले केही छैन।', 'Show more': 'थप देखाउनुहोस्', 'Leave without saving?': 'सुरक्षित नगरी जाने?', 'Delete this?': 'यो मेटाउने?', 'Still needed': 'अझै चाहिन्छ', 'Save': 'सुरक्षित गर्नुहोस्', 'Delete': 'मेटाउनुहोस्', 'A file is saved.': 'फाइल सुरक्षित छ।', 'Nothing found.': 'केही भेटिएन।', 'Edit': 'सम्पादन', 'Add a line': 'लाइन थप्नुहोस्', 'Reports': 'प्रतिवेदनहरू', 'From': 'देखि', 'To': 'सम्म', 'Total': 'जम्मा', 'Amounts in': 'रकम', 'Site': 'साइट', 'Record production or a load': 'उत्पादन वा लोड राख्नुहोस्', 'Daily work': 'दैनिक काम', 'BOQ and billing': 'BOQ र बिल', 'Contracts': 'सम्झौता', 'Purchasing': 'खरिद', 'Finance': 'वित्त', 'Labour and payroll': 'कामदार र तलब', 'Equipment': 'उपकरण', 'Quality and documents': 'गुणस्तर र कागजात', 'Audit': 'लेखापरीक्षण',
}
let lang: 'en' | 'ne' = 'en'
export const setLang = (next: 'en' | 'ne') => void (lang = next)
export const getLang = () => lang
export const t = (text: string) => (lang === 'ne' ? ne[text] ?? text : text)
export const nepali = (text: string) => ne[text]
