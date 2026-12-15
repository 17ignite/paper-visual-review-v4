"""V3 teaching plans, assets and mode-isolated jobs. No model or network calls."""
import copy
import io
import json
import re
import time
from pathlib import Path
from PIL import Image
from markdown_it import MarkdownIt

CONTENT = ('structure','background','terms','knowledge_dependencies','mechanisms','visual_coverage','source_display','formula_explanations','evidence_explained','readability')
CHECKS = ('scientific','figures','visual_desktop','visual_narrow','offline','md_html_consistent')
SUBTYPES = {'original_figure','original_table','original_formula','original_algorithm','source_detail','concept','mechanism','math','architecture','comparison','animation'}
GROUPS = ('concepts','source_inventory','formula_inventory','mechanisms','visuals')


def content_resources(root):
    """Teaching instructions and authoring templates, excluding renderer assets."""
    paths = {p for p in (root/'references').rglob('*') if p.is_file() and p.suffix.lower() in {'.md','.json'}}
    paths.update(p for p in (root/'assets/v3').rglob('*') if p.is_file() and p.suffix.lower() in {'.md','.json'})
    template = root/'assets/report_template.md'
    if template.is_file():paths.add(template)
    return {p.relative_to(root).as_posix(): __import__('hashlib').sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def canonical(mode):
    return {'standard':'read','deep':'derive'}.get(mode, mode)


def units(source):
    tokens = MarkdownIt().parse(source)
    result = []
    lines = source.splitlines()
    for i,t in enumerate(tokens):
        if t.type == 'heading_open' and t.tag == 'h2' and t.level == 0:
            result.append((tokens[i+1].content, t.map[0]))
    return [(title, '\n'.join(lines[start:(result[i+1][1] if i+1<len(result) else len(lines))])) for i,(title,start) in enumerate(result)]


def body_text(source):
    return '\n'.join(t.content for t in MarkdownIt().parse(source) if t.type == 'inline')


def content(source, mode):
    errors=[]
    expected = (['研究问题和主要主张','主张—证据对照','方法、模型与隐藏假设','实验设计、对照和统计可靠性','替代解释、参数敏感性及泛化','创新性和与已有工作的关系','可复现性和原文一致性','主要问题、次要问题和改进建议'] if mode=='review' else
                ['论文概览与核心发现','前置知识','研究背景与价值','已有方法与研究缺口','整体方法与研究路线','mechanism','experiment','创新点与贡献','全文总结'])
    roles=[]
    for number,(title,section) in enumerate(units(source),1):
        match=re.fullmatch(r'(\d{2})\s+(.+)',title)
        if not match or int(match[1])!=number:
            errors.append('V3 headings must be sequential: '+title)
            continue
        role=match[2]
        if re.fullmatch(r'(?:核心机制|核心论证|模型假设|分类框架)[｜|].+',role): role='mechanism'
        if re.fullmatch(r'(?:实验设计与结果|理论验证与结果|研究证据与归纳)[｜|].+',role): role='experiment'
        if not (roles and role in {'mechanism','experiment'} and roles[-1]==role): roles.append(role)
        if not any(t.type=='paragraph_open' for t in MarkdownIt().parse(section)):
            errors.append('V3 unit needs actual explanation: '+title)
    if roles!=expected: errors.append('V3 required ordered roles: '+' → '.join(expected))
    return errors,[]


def decode(data):
    if not data: raise ValueError('Empty image')
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in {'PNG','GIF'}: raise ValueError('Only decoded PNG/GIF supported')
            fmt,width,height=im.format,im.width,im.height
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            for frame in range(getattr(im,'n_frames',1)):
                im.seek(frame); im.load()
    except Exception as exc: raise ValueError('Image cannot be decoded: '+str(exc)) from exc
    if width<2 or height<2: raise ValueError('Image dimensions too small')
    return fmt,width,height


def plan_errors(plan,row):
    errors=[]
    if plan.get('example_only') or plan.get('schema_version')!=3 or plan.get('paper_id')!=row['paper_id'] or plan.get('mode')!=row['mode']:
        errors.append('Plan schema/paper/mode mismatch or example_only')
    if any(not isinstance(plan.get(g),list) or any(not isinstance(i,dict) for i in plan[g]) for g in GROUPS):
        return errors+['Plan requires object lists: '+', '.join(GROUPS)]
    lookup={}
    for group in GROUPS:
        if not isinstance(plan.get(group),list): errors.append('Plan requires list '+group); continue
        for item in plan[group]:
            ident=item.get('id')
            if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',ident) or ident in lookup: errors.append('Plan IDs must be unique safe identifiers')
            lookup[ident]=item
            if not item.get('location') and group not in {'source_inventory','formula_inventory'}: errors.append('Plan item needs location: '+str(ident))
            if not item.get('status'): errors.append('Plan item needs status: '+str(ident))
    visual_ids={v['id'] for v in plan.get('visuals',[]) if v.get('id')}
    for group in GROUPS:
        for item in plan.get(group,[]):
            for field in ('depends_on','source_ids','visual_ids'):
                for ident in item.get(field,[]):
                    if ident not in (visual_ids if field=='visual_ids' else lookup): errors.append('Unknown plan reference: '+str(ident))
            if group=='visuals' and (item.get('subtype') not in SUBTYPES or not item.get('goal') or not item.get('tool') or not isinstance(item.get('required'),bool)):
                errors.append('Visual needs subtype/goal/tool/required: '+str(item.get('id')))
    visiting=set(); done=set()
    def visit(ident):
        if ident in visiting: errors.append('Concept dependency cycle: '+ident); return
        if ident in done:return
        visiting.add(ident)
        for dep in lookup.get(ident,{}).get('depends_on',[]):visit(dep)
        visiting.remove(ident);done.add(ident)
    for item in plan.get('concepts',[]):
        if isinstance(item.get('id'),str):visit(item['id'])
    if row['mode']!='review':
        if not plan.get('concepts') or not plan.get('mechanisms'):errors.append('Teaching plan requires concepts and mechanisms')
        for group in ('source_inventory','formula_inventory'):
            if not plan.get(group) and not any(x.get('scope')==group and x.get('reason') for x in plan.get('exceptions',[])):
                errors.append('Empty inventory requires reviewed exception scope/reason: '+group)
    return errors


def qa_errors(qa,mode):
    errors=[]
    if qa.get('schema_version')!=3 or qa.get('example_only'): errors.append('V3 QA schema required; template cannot be submitted')
    required=CONTENT if mode!='review' else ('structure','evidence_explained','readability')
    notes=qa.get('content_review_notes',[])
    for check in (*required,*CHECKS):
        note=next((x for x in notes if x.get('check')==check),None)
        if not note or not all(note.get(k) for k in ('question','report_location','source_location','finding')) or 'revision' not in note:
            errors.append('V3 QA detailed note required: '+check); continue
        status=note.get('status')
        value=qa.get('content_review' if check in CONTENT else 'checks',{}).get(check)
        if check in required or check in {'scientific','figures','md_html_consistent'}:
            if status not in {'passed','not_applicable'}:errors.append('V3 semantic check must pass: '+check)
        elif status not in {'passed','not_applicable','not_checked'}: errors.append('V3 check invalid status: '+check)
        if status=='passed' and value is not True:errors.append('QA boolean/status mismatch: '+check)
        if status=='not_applicable' and not note.get('reason'):errors.append('QA not_applicable needs reason: '+check)
        if status=='not_checked' and not qa.get('limitations'):errors.append('Unperformed checks require limitations: '+check)
    questions=qa.get('comprehension_questions',[])
    categories={'purpose','terms','mechanisms','math','figures'} if mode!='review' else {'purpose','evidence','assumptions'}
    if not categories <= {q.get('category') for q in questions}: errors.append('Comprehension questions need categories: '+', '.join(sorted(categories)))
    for q in questions:
        if not q.get('question') or not q.get('report_location') or not q.get('answer') or q.get('result') not in {'passed','not_applicable'} or 'revision' not in q:
            errors.append('Comprehension question needs actual answer/location/result/revision')
        if q.get('result')=='not_applicable' and not q.get('reason'):errors.append('Question not_applicable requires reason')
    return errors


def install(e):
    old_prepare,old_save,old_indexes=e.prepare,e.save,e.indexes
    old_check,old_render,old_recover=e.check_report,e.render,e.recover_assets
    old_profile=e.profile_content
    def save(out,m):
        if '_master' in m:
            master=m['_master']
            master['managed']=m['managed']
            for row in m['papers'].values():master['papers'][row.get('job_id',row['paper_id'])]=row
            for key in ('last_run','pending_writes'):
                if key in m:master[key]=m[key]
                else:master.pop(key,None)
            old_save(out,master)
        else:old_save(out,m)
    e.save=save
    e.indexes=lambda out,m:old_indexes(out,m.get('_master',m))
    e.profile_content=lambda source,mode:content(source,mode) if mode in {'read','derive','review'} else old_profile(source,mode)
    e.render=lambda source,title='论文精读',profile=2:old_render(source,title,profile)
    def recover(out,row):
        for a in row.get('assets',[]):
            target=e.inside(out,a['asset_path'])
            cached=out/e.META/'cache'/'asset_bytes'/a['sha256']
            if not target.exists() and cached.is_file() and e.filehash(cached)==a['sha256']:e.atomic(target,cached.read_bytes())
            if not target.exists() and a.get('kind')=='cropped' and a.get('source_document','main')!='main':
                doc=row.get('source_documents',{}).get(a['source_document'])
                if doc:
                    proxy=dict(full_sha256=doc['sha256'],source_paths=doc['source_paths'])
                    try:
                        data=e.crop_bytes(proxy,a['pdf_page'],a['bbox'],a.get('dpi',160))
                        if e.digest(data)==a['sha256']:e.atomic(target,data)
                    except (ValueError,OSError):pass
        old_recover(out,row)
    e.recover_assets=recover
    def check(out,row,source=None,evidence=None):
        errors=old_check(out,row,source,evidence)
        if row.get('report_profile_version',1)<3:return errors
        if source is None:
            if not row.get('md_path') or not e.inside(out,row['md_path']).exists():return errors
            source=e.inside(out,row['md_path']).read_text(encoding='utf-8')
        if evidence is None:
            evidence=e.readjson(e.inside(out,row['evidence_path'])) if row.get('evidence_path') and e.inside(out,row['evidence_path']).exists() else {}
        referenced=set(e.image_paths(source)); registry={a['asset_path']:a for a in evidence.get('assets',[])}
        for rel in referenced:
            try:decode(e.inside(out,rel).read_bytes())
            except (OSError,ValueError) as exc:errors.append(str(exc))
            if rel in registry and registry[rel].get('pdf_page') is not None:
                try:e.validate_document_location(registry[rel],e.document_registry(evidence,row),True)
                except ValueError as exc:errors.append(str(exc))
        if row['mode']=='review':return errors
        if not row.get('visual_plan_path'):return errors+['V3 visual plan required']
        plan=e.readjson(e.inside(out,row['visual_plan_path']))
        errors+=plan_errors(plan,row)
        sections=units(source)
        lookup={i['id']:i for group in GROUPS for i in plan.get(group,[])}
        for v in plan.get('visuals',[]):
            if not v.get('required'):continue
            if v.get('status')=='not_applicable' and v.get('exception_reason'):continue
            rel=v.get('asset_path'); asset=registry.get(rel,{})
            if v.get('status')!='verified' or rel not in referenced or asset.get('plan_id')!=v['id'] or asset.get('subtype')!=v.get('subtype'):
                errors.append('Required visual not verified/referenced: '+v['id']);continue
            for source_id in v.get('source_ids',[]):
                original=lookup.get(source_id,{})
                if original in plan.get('source_inventory',[])+plan.get('formula_inventory',[]) and asset.get('kind')!='explanatory':
                    if original.get('pdf_page')!=asset.get('pdf_page') or original.get('source_document','main')!=asset.get('source_document','main') or original.get('source_label','') not in asset.get('source_label',''):
                        errors.append('Visual source does not match planned inventory: '+v['id'])
            matching=[body for title,body in sections if v['location'] in title]
            if not matching or rel not in e.image_paths('\n'.join(matching)):errors.append('Visual not at planned chapter: '+v['id'])
            if asset.get('kind')=='explanatory' and not ('教学' in '\n'.join(matching) or '示意' in '\n'.join(matching)):errors.append('Teaching visual needs explicit caption: '+v['id'])
            if rel and rel.lower().endswith('.gif'):
                backup=asset.get('static_backup')
                if not backup or backup not in referenced or not backup.lower().endswith('.png'):errors.append('GIF needs referenced static_backup PNG: '+v['id'])
        for group in GROUPS[:-1]:
            for item in plan.get(group,[]):
                needed=item.get('required',False) or item.get('visual_required',False)
                if not needed:continue
                if item.get('status')=='not_applicable' and item.get('exception_reason'):continue
                linked=[v for v in plan['visuals'] if v['id'] in item.get('visual_ids',[]) or item['id'] in v.get('source_ids',[])]
                if item.get('status')!='verified' or not linked:errors.append('Required teaching/source item incomplete: '+item['id'])
                if group in {'concepts','mechanisms'} and not any(registry.get(v.get('asset_path'),{}).get('kind')=='explanatory' for v in linked):errors.append('Teaching image required for '+item['id'])
                if group=='formula_inventory' and not any(v.get('subtype')=='original_formula' for v in linked):errors.append('Formula screenshot required for '+item['id'])
                if group=='formula_inventory':
                    location=item.get('explanation_location')
                    explanation='\n'.join(body for title,body in sections if location and location in title)
                    if not explanation or '$' not in body_text(explanation):errors.append('Formula needs editable math and actual explanation_location: '+item['id'])
        if plan.get('visuals') and not any(registry.get(v.get('asset_path'),{}).get('kind')=='explanatory' for v in plan['visuals']):
            errors.append('V3 teaching visuals cannot be replaced by source figures or lists')
        backup_paths={a.get('static_backup') for a in registry.values() if a.get('static_backup')}
        row['visual_counts']=dict(teaching=len({a['sha256'] for rel,a in registry.items() if rel in referenced and rel not in backup_paths and a.get('kind')=='explanatory' and not a.get('parent_asset')}),
                                  original=len({(a.get('source_document','main'),a.get('source_label')) for rel,a in registry.items() if rel in referenced and a.get('kind')!='explanatory'}))
        return errors
    e.check_report=check
    def prepare(args,out,m):
        started=time.perf_counter()
        # Legacy fixture/API calls remain entirely on the old branch.
        if e.REPORT_PROFILE_VERSION<3:return old_prepare(args,out,m)
        supplied=e.readjson(args.config) if args.config else {}
        unknown=set(supplied)-set(e.DEFAULTS)-{'input_paths','output_dir'}
        if unknown:raise ValueError('Unknown config keys: '+str(sorted(unknown)))
        if (args.force or supplied.get('force')) and not args.paper:raise ValueError('--force requires --paper ID')
        requested=args.mode or supplied.get('mode')
        if requested=='quick':raise ValueError('New quick mode removed; use read. Legacy output-only resume is supported.')
        if requested and canonical(requested) not in {'read','derive','review'}:raise ValueError('Unsupported mode')
        if requested in {'standard','deep'}:print('Mode alias '+requested+' → '+canonical(requested))
        for key,row in m['papers'].items():row.setdefault('job_id',key)
        explicit_inputs=args.input or supplied.get('input_paths')
        if not explicit_inputs and not requested and not args.force:
            targets=list(m['papers'].values())
        else:
            paths=explicit_inputs or [p for r in m['papers'].values() if not args.paper or r['paper_id']==args.paper for p in r['source_paths']]
            pdfs,_=e.discover(paths,bool(args.recursive or supplied.get('recursive')),out)
            targets=[];seen=set()
            mode=canonical(requested or 'read')
            profile=e.REPORT_PROFILE_VERSION
            for pdf in pdfs:
                try:sha=e.filehash(pdf)
                except OSError as exc:
                    m.setdefault('discovery_errors',[]).append(dict(path=str(pdf),stage='fingerprint',error=str(exc)));continue
                if sha in seen:continue
                seen.add(sha)
                prior=[r for r in m['papers'].values() if r['full_sha256']==sha]
                pid=prior[0]['paper_id'] if prior else sha[:12]
                length=12
                while not prior and any(r['paper_id']==pid and r['full_sha256']!=sha for r in m['papers'].values()):
                    length+=4;pid=sha[:length]
                if args.paper and pid!=args.paper:continue
                latest=next((r for r in reversed(prior) if r.get('mode')==mode and r.get('report_profile_version')==profile),{})
                settings=dict(latest.get('prepare_config',{}))
                settings.update({k:v for k,v in supplied.items() if k in e.DEFAULTS})
                settings.update({k:getattr(args,k) for k in e.DEFAULTS if getattr(args,k,None) is not None})
                settings['mode']=mode
                context=settings.get('research_context')
                resources=content_resources(e.ROOT)
                if profile>=4:
                    import v4
                    resources=v4.content_resources(e.ROOT)
                request=dict(settings={k:settings.get(k,e.DEFAULTS[k]) for k in ('html','dpi')},context=e.filehash(context) if context else None,
                             resources=resources)
                if profile >= 4 and mode in {"read", "derive"}:
                    request["teaching_contract"] = v4.STRICT_TEACHING
                    request["teaching_density"] = v4.teaching_density.VERSION
                key=f'{pid}__{mode}__p{profile}__{e.fingerprint(request)[:16]}'
                if key not in m['papers']:
                    row=dict(full_sha256=sha,paper_id=pid,job_id=key,source_paths=[str(pdf)],title=pdf.stem,year='unknown',status='pending',assets=[],limitations=[],report_profile_version=profile,mode=mode,prepare_config=settings)
                    if "teaching_contract" in request:
                        row["required_teaching_contract"] = request["teaching_contract"]
                        row["required_teaching_density"] = request["teaching_density"]
                    m['papers'][key]=row
                targets.append(m['papers'][key])
        if not targets:
            if m.get('discovery_errors'):
                m['last_run']=dict(discovered=0,skipped=0,prepared=0,failed=len(m['discovery_errors']),discovery_errors=m['discovery_errors']);e.indexes(out,m);return
            raise ValueError('No matching readable input/job')
        total=dict(discovered=0,skipped=0,prepared=0,failed=0,discovery_errors=[])
        for row in targets:
            if not explicit_inputs and not requested and not args.force and row.get('report_profile_version',1)<3 and row['status'] in e.COMPLETE:
                e.recover_assets(out,row)
                if not e.check_report(out,row):
                    if row.get('html_enabled',True) and (not row.get('html_path') or not e.inside(out,row['html_path']).exists() or row.get('render_fingerprint')!=e.render_fingerprint()):e.render_row(out,m,row)
                    total['skipped']+=1;e.save(out,m);continue
            a=copy.copy(args);a.mode=row['mode'];a.input=row['source_paths'];a.paper=row['paper_id'];a.config=None
            if explicit_inputs:
                aliases,_=e.discover(explicit_inputs,bool(args.recursive or supplied.get('recursive')),out)
                for alias in aliases:
                    try:
                        if e.filehash(alias)==row['full_sha256'] and str(alias) not in row['source_paths']:row['source_paths'].append(str(alias))
                    except OSError:pass
            # Preserve config supplied flags including JSON-only booleans.
            for k,v in supplied.items():
                if k in e.DEFAULTS and k!='mode' and getattr(args,k,None) is None:setattr(a,k,v)
            view=dict(schema=m.get('schema',1),papers={row['paper_id']:row},managed=m['managed'],_master=m)
            prior_profile=e.REPORT_PROFILE_VERSION
            try:
                e.REPORT_PROFILE_VERSION=row.get('report_profile_version',1)
                old_prepare(a,out,view)
            finally:e.REPORT_PROFILE_VERSION=prior_profile
            if row.get('report_profile_version')>=4 and row.get('status')=='pending' and row.get('stage')=='awaiting_agent_review':
                row['stage']='awaiting_teaching_plan'
            for k in ('discovered','skipped','prepared','failed'):total[k]+=view.get('last_run',{}).get(k,0)
            total['discovery_errors']+=view.get('last_run',{}).get('discovery_errors',[])
        total['discovery_errors']+=m.pop('discovery_errors',[]);total['failed']+=len(total['discovery_errors'])
        total['seconds']=round(time.perf_counter()-started,4)
        m['last_run']=total;e.indexes(out,m)
    e.prepare=prepare


def choose(m,paper=None,mode=None):
    rows=[r for r in m['papers'].values() if (not paper or r['paper_id']==paper) and (not mode or r['mode']==canonical(mode) or (r.get('report_profile_version',1)<3 and r['mode']==mode))]
    if not rows:raise ValueError('No matching job')
    return rows


def one(m,paper,mode=None):
    rows=choose(m,paper,mode)
    if len(rows)>1:
        if not mode:raise ValueError('Multiple jobs; supply --mode (or --job for an exact config)')
        return rows[-1]
    return rows[0]


def save_plan(e,args,out,m,row):
    plan=e.readjson(args.plan)
    errors=plan_errors(plan,row)
    if errors:raise ValueError('; '.join(errors))
    prior=e.readjson(e.inside(out,row['visual_plan_path'])) if row.get('visual_plan_path') else None
    if prior:
        oldids={i['id'] for g in GROUPS for i in prior.get(g,[]) if i.get('required') or i.get('visual_required')}
        newids={i['id'] for g in GROUPS for i in plan[g]}
        if not oldids<=newids:raise ValueError('Cannot silently remove required plan items; use explicit exceptions')
    rev=e.fingerprint(plan)[:16];rel=f'{e.META}/visual_plans/{row.get("job_id",row["paper_id"])}__{rev}.json'
    e.managed_write(out,m,rel,json.dumps(plan,ensure_ascii=False,indent=2));row['visual_plan_path']=rel;row['stage']='figures'
    if row.get('report_profile_version',1)>=4:
        row['teaching_review_stale']=True
    e.save(out,m)
    print(json.dumps(dict(plan_path=rel,job_id=row.get('job_id')),ensure_ascii=False))


def register(e,args,out,m,row):
    meta=e.readjson(args.metadata);data=Path(args.file).read_bytes();fmt,w,h=decode(data);sha=e.digest(data)
    if meta.get('example_only') or meta.get('paper_id',row['paper_id'])!=row['paper_id']:raise ValueError('Asset example/owner mismatch')
    if meta.get('sha256') and meta['sha256']!=sha:raise ValueError('Asset hash mismatch')
    if not row.get('visual_plan_path'):raise ValueError('Save plan before registering assets')
    plan=e.readjson(e.inside(out,row['visual_plan_path']));visual=next((v for v in plan['visuals'] if v['id']==args.plan_id),None)
    if not visual or meta.get('subtype')!=visual['subtype']:raise ValueError('Unknown plan_id/subtype mismatch')
    if meta.get('kind') not in {'original','cropped','explanatory'} or not meta.get('basis') or not meta.get('generator') or not meta.get('source_label'):raise ValueError('Asset needs kind/basis/generator/source_label')
    if meta.get('kind')=='explanatory' and meta.get('bbox') is not None:raise ValueError('Teaching asset bbox must be null')
    if meta.get('kind')=='explanatory' and meta.get('pdf_page') is not None:
        e.validate_document_location(meta,e.document_registry(dict(supplementary_documents=meta.get('supplementary_documents',[])),row),True)
    if meta.get('kind')!='explanatory':
        docs=e.document_registry(dict(supplementary_documents=meta.get('supplementary_documents',[])),row)
        e.validate_document_location(meta,docs)
        bbox=meta.get('bbox')
        if not isinstance(bbox,list) or len(bbox)!=4 or not bbox[0]<bbox[2] or not bbox[1]<bbox[3]:raise ValueError('Source asset needs valid bbox')
        original=meta.get('source_path')
        if not original and meta.get('source_document','main')=='main':original=e.source_path(row)
        if original:
            with e.fitz.open(original) as document:
                page=document[meta['pdf_page']-1];rect=e.fitz.Rect(bbox)
                if not page.rect.contains(rect) or rect.is_empty or rect.get_area()/page.rect.get_area()>.94:raise ValueError('Source bbox outside page or full-page image')
    if meta.get('asset_path'):
        proposed=Path(meta['asset_path'])
        if not proposed.parts or proposed.parts[0]!='assets' or len(proposed.parts)!=2 or '..' in proposed.parts:raise ValueError('Asset path traversal rejected')
    if meta.get('source_path'):
        source=Path(meta['source_path']).resolve()
        if e.filehash(source)!=meta.get('source_sha256'):raise ValueError('Local source identity mismatch')
        row.setdefault('source_documents',{})[meta.get('source_document','main')]=dict(sha256=meta['source_sha256'],source_paths=[str(source)])
    rel=f'assets/{row["paper_id"]}__{args.plan_id}__{sha[:16]}.{fmt.lower()}'
    target=e.inside(out,rel)
    if target.exists() and e.filehash(target)!=sha:raise ValueError('Asset conflict')
    e.atomic(target,data);e.atomic(out/e.META/'cache'/'asset_bytes'/sha,data)
    generation={k:meta[k] for k in ('generation','generator_code','generator_params','random_seed','tool_versions') if k in meta}
    if generation:e.writejson(out/e.META/'cache'/'asset_generation'/f'{sha}.json',generation)
    record={k:v for k,v in meta.items() if k not in {'asset_path','width','height','sha256','example_only','supplementary_documents','source_path',*generation}}
    record.update(paper_id=row['paper_id'],plan_id=args.plan_id,asset_path=rel,sha256=sha,width=w,height=h)
    row['assets']=[a for a in row.get('assets',[]) if a['asset_path']!=rel]+[record]
    visual['asset_path']=rel;visual['status']='registered'
    revision=e.fingerprint(plan)[:16];newrel=f'{e.META}/visual_plans/{row.get("job_id",row["paper_id"])}__{revision}.json'
    e.managed_write(out,m,newrel,json.dumps(plan,ensure_ascii=False,indent=2));row['visual_plan_path']=newrel
    if row.get('report_profile_version',1)>=4:
        row['teaching_review_stale']=True
    e.save(out,m)
    print(json.dumps(record,ensure_ascii=False))
