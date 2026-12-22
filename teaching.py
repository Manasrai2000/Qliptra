"""Stable question types and separate teaching dimensions for activities and guides."""
import re
import workbook

# Activity, Bloom level, observable assessment cue.
TYPES = {
    'MCQ': ('Individual quiz','Understand','Ask why one distractor is incorrect.'),
    'True / false': ('Vote and justify','Evaluate','Ask for a correction to each false statement.'),
    'Fill blanks': ('Partner check','Recall','Read the completed sentence aloud and check the missing term.'),
    'Matching': ('Card sort','Understand','Ask learners to justify each pair.'),
    'Sequencing': ('Order cards','Apply','Ask learners to explain the direction or pattern.'),
    'Comparison': ('Compare objects','Analyze','Ask which quantity is greater and why.'),
    'Calculation': ('Guided practice','Apply','Model one step with counters and check the result independently.'),
    'Word problem': ('Think, pair, share','Apply','Identify the quantities, operation and unit before solving.'),
    'Diagram': ('Visual inquiry','Analyze','Ask learners to point to the labels or objects supporting the answer.'),
    'Reading': ('Close reading','Understand','Locate the sentence that supports the response.'),
    'Language': ('Word workshop','Apply','Check meaning and spelling in a new sentence.'),
    'Creative': ('Create and share','Create','Invite different valid responses and ask learners to explain their choices.'),
    'Experiment': ('Hands-on investigation','Analyze','Record a prediction, observation and conclusion.'),
    'Reflection': ('Personal reflection','Evaluate','Accept different experiences and assess reasoning, not personal details.'),
    'Oral': ('Partner talk','Understand','Listen for a clear response and one relevant detail.'),
    'Short answer': ('Quick check','Recall','Check the central idea and ask for a supporting example.'),
    'Extended answer': ('Independent writing','Analyze','Look for a claim, evidence and a clear explanation.')
}

def classify(prompt,section='',options=(),visual=False):
    text=section+' '+prompt
    def has(pattern):return bool(re.search(pattern,text,re.I))
    if has(r'true.{0,12}false|सही.{0,10}गलत'):return 'True / false'
    if has(r'\bmatch(?:ing)?\b|मिलान|जोड़ी'):return 'Matching'
    if has(r'\b(draw|sketch|design|compose|paste|colour in)\b|चित्र बन|रंग भर|रचना कीजिए'):return 'Creative'
    if has(r'\b(experiment|observe|predict|investigate)\b|प्रयोग करके|अवलोकन'):return 'Experiment'
    if has(r'ascending|descending|missing numbers|number series|arrange in|क्रम में'):return 'Sequencing'
    if has(r'compare|[<>]|तुलना'):return 'Comparison'
    if has(r'fill.{0,16}blank|रिक्त|खाली स्थान|छूटे'):return 'Fill blanks'
    if has(r'choose|multiple.choice|बहु.?वैकल्पिक|सही विकल्प|tick.{0,15}correct') or len(options)>=2:return 'MCQ'
    if re.fullmatch(r'[\d\s+×−–=/?.÷*-]+',prompt.strip()) and re.search(r'[+×−–÷-]',prompt):return 'Calculation'
    if has(r'___|fill.{0,16}blank|रिक्त|खाली स्थान|छूटे'):return 'Fill blanks'
    if has(r'favourite|your family|how do you feel|your own|आपके|आपको|अपने अनुभव'):return 'Reflection'
    if has(r'विलोम|संज्ञा|विशेषण|सर्वनाम|वचन|पर्याय|व्याकरण|तुक|शब्द|antonym|synonym|grammar'):return 'Language'
    if re.search(r'\d+',prompt) and has(r'how many|how much|कितने|कितनी'):return 'Word problem'
    if visual or workbook.visual_prompt(prompt):return 'Diagram'
    if has(r'oral|मौखिक'):return 'Oral'
    if has(r'passage|story|poem|कविता|कहानी|पाठ बोध'):return 'Reading'
    if has(r'explain|describe|discuss|विस्तार|वर्णन'):return 'Extended answer'
    return 'Short answer'


def tag(q):
    visual=bool(q.get('asset_ids') or q.get('visual') or workbook.visual_prompt(q['prompt']))
    kind=q.get('question_type')
    if kind not in TYPES:
        kind=classify(q['prompt'],q.get('section',''),q.get('options',[]),visual)
    activity,level,cue=TYPES[kind]
    q.update(question_type=kind,visual=visual,activity=activity,bloom=level,teacher_note=cue)
    return q


def guide(questions):
    return [dict(id=q['id'],pages=q['pages'],number=q['number'],question_type=q['question_type'],
                 visual=q['visual'],bloom=q['bloom'],activity=q['activity'],prompt=q['prompt'],
                 expected=q.get('answer') or q.get('solution') or None,
                 evidence=q.get('evidence',''),teacher_note=q['teacher_note'],
                 review='approved' if q['approved'] else 'draft') for q in questions]
