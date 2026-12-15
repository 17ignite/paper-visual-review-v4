"""V301–V320 deterministic contract regressions; synthetic content, no science claims."""
import argparse
import copy
import io
import json
import re
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import paper_review as e
import v3
import tests_engine as legacy_tests


class V3Tests(unittest.TestCase):
    def setUp(self):
        legacy_tests.EngineTests.setUp(self)
        quiet=patch('v3.print',create=True);quiet.start();self.addCleanup(quiet.stop)
    makepdf=legacy_tests.EngineTests.makepdf
    legacy_prep=legacy_tests.EngineTests.prep
    draft=legacy_tests.EngineTests.draft

    def prep(self,mode=None,**kw):
        return self.legacy_prep(profile=3,mode=mode,**kw)

    def args(self,**kw):return argparse.Namespace(**kw)

    def fixture(self):
        row=self.prep()
        plan=dict(schema_version=3,paper_id=row['paper_id'],mode=row['mode'],status='planned',
            concepts=[dict(id='C1',term='Test concept',level='L4',depends_on=[],location='02 前置知识',visual_required=True,status='verified',visual_ids=['V1'])],
            mechanisms=[dict(id='M1',name='Test mechanism',location='06 核心机制',visual_required=True,status='verified',visual_ids=['V1'])],
            source_inventory=[dict(id='S1',source_document='main',pdf_page=1,source_label='Figure 1',kind='figure',required=True,status='verified',visual_ids=['V2'])],
            formula_inventory=[],exceptions=[dict(scope='formula_inventory',reason='Synthetic fixture has no formulas')],
            visuals=[dict(id='V1',subtype='concept',required=True,goal='Understand the fixture',source_ids=['C1','M1'],location='02 前置知识',tool='programmatic',status='planned'),
                     dict(id='V2',subtype='original_figure',required=True,goal='See source evidence',source_ids=['S1'],location='07 实验设计与结果',tool='pdf_crop',status='planned')])
        self.planfile=self.root/'plan.json';e.writejson(self.planfile,plan)
        v3.save_plan(e,self.args(plan=str(self.planfile)),self.out,self.m,row)
        records=[]
        for i,visual in enumerate(plan['visuals']):
            image=Image.new('RGB',(320,180),'white');draw=ImageDraw.Draw(image);draw.rectangle((20,20,110+i*60,140),outline='blue',width=4);draw.text((130,50),'SYNTHETIC TEST',fill='black')
            file=self.root/f'{visual["id"]}.png';image.save(file)
            meta=dict(kind='explanatory' if i==0 else 'cropped',subtype=visual['subtype'],basis='Synthetic fixture',generator='programmatic' if i==0 else 'pdf_crop',source_label='Figure 1',bbox=None if i==0 else [20,20,300,200],pdf_page=1,source_document='main')
            metadata=self.root/f'{visual["id"]}.json';e.writejson(metadata,meta)
            v3.register(e,self.args(metadata=str(metadata),file=str(file),plan_id=visual['id']),self.out,self.m,row)
            records.append(row['assets'][-1])
        plan=e.readjson(self.out/row['visual_plan_path'])
        for visual in plan['visuals']:visual['status']='verified'
        e.writejson(self.planfile,plan);v3.save_plan(e,self.args(plan=str(self.planfile)),self.out,self.m,row)
        titles=['论文概览与核心发现','前置知识','研究背景与价值','已有方法与研究缺口','整体方法与研究路线','核心机制｜具体合成过程','实验设计与结果｜合成材料','创新点与贡献','全文总结']
        sections=[]
        for i,title in enumerate(titles,1):
            pic=records[0]['asset_path'] if i in (2,6) else records[1]['asset_path'] if i==7 else None
            sections.append(f'## {i:02d} {title}\n\n这是合成材料的解释正文，不是实际科学结果。'+(f'\n\n![教学示意或原始合成材料]({pic})\n\n教学示意及原始合成材料：标签和箭头用于测试。' if pic else ''))
        source='# 合成 V3 报告\n\n'+'\n\n'.join(sections)
        args=self.draft(row);Path(args.markdown).write_text(source,encoding='utf-8')
        qa=dict(schema_version=3,checks=dict.fromkeys(v3.CHECKS,True),content_review=dict.fromkeys(v3.CONTENT,True),limitations=[],content_review_notes=[],comprehension_questions=[])
        for key in (*v3.CONTENT,*v3.CHECKS):
            qa['content_review_notes'].append(dict(check=key,status='passed',question=f'合成样例中{key}能否定位？',report_location='02 前置知识',source_location='main PDF p1',finding='Checked synthetic fixture only; not scientific acceptance',revision=''))
        for category in ('purpose','terms','mechanisms','math','figures'):
            qa['comprehension_questions'].append(dict(category=category,question=f'样例{category}是什么？',answer='这是合成示例的检验对象，不是科研结论。',report_location='02 前置知识',result='passed',revision=''))
        e.writejson(args.qa,qa)
        return row,args,plan,qa

    def test_v301_modes_default_alias_and_quick_rejection(self):
        self.assertEqual(self.prep()['mode'],'read')
        self.prep(mode='deep');self.assertIn('derive',{r['mode'] for r in self.m['papers'].values()})
        with self.assertRaisesRegex(ValueError,'quick'):self.prep(mode='quick')

    def test_v302_legacy_resume_preserves_profile(self):
        old=self.legacy_prep(mode='quick');old['report_profile_version']=1
        self.prep(input=None)
        self.assertEqual(old['mode'],'quick');self.assertEqual(old['report_profile_version'],1)

    def test_v302_completed_v2_resume_ignores_new_teaching_docs(self):
        old=self.legacy_prep(profile=2)
        args=self.draft(old);Path(args.markdown).write_text(legacy_tests.EngineTests.v2_source(self),encoding='utf-8')
        qa=e.readjson(args.qa);qa['content_review']=dict.fromkeys(e.CONTENT_CHECKS,True);e.writejson(args.qa,qa)
        e.commit(args,self.out,self.m,old);prior=old['config_fingerprint']
        self.prep(input=None)
        self.assertEqual(self.m['last_run']['skipped'],1);self.assertEqual(old['status'],'completed');self.assertEqual(old['config_fingerprint'],prior)

    def test_v303_modes_are_separate_and_share_cache(self):
        self.prep();self.prep(mode='derive');self.prep(mode='review')
        rows=list(self.m['papers'].values());self.assertEqual(len(rows),3)
        self.assertEqual(len({r['cache_path'] for r in rows}),1)
        self.assertEqual(len({r['job_id'] for r in rows}),3)

    def test_v304_context_changes_create_config_variant(self):
        self.prep();context=self.root/'context.txt';context.write_text('Different direction')
        self.prep(research_context=str(context));self.assertEqual(len(self.m['papers']),2)

    def test_v304_nested_teaching_templates_invalidate_content_css_only_renders(self):
        isolated = self.root/'skill-copy'
        shutil.copytree(e.ROOT/'assets',isolated/'assets')
        shutil.copytree(e.ROOT/'references',isolated/'references')
        nested=isolated/'references/v3/test-teaching.md';nested.parent.mkdir(exist_ok=True)
        nested.write_text('Initial nested teaching rule',encoding='utf-8')
        derive=isolated/'assets/v3/derive-report.md';derive.parent.mkdir(exist_ok=True)
        if not derive.exists():derive.write_text('Initial derive template',encoding='utf-8')
        with patch.object(e,'ROOT',isolated):
            first,args,_,_=self.fixture();e.commit(args,self.out,self.m,first)
            old_fingerprint=first['config_fingerprint']
            nested.write_text('Changed nested teaching rule',encoding='utf-8')
            self.prep()
            self.assertEqual(len(self.m['papers']),2)
            second=list(self.m['papers'].values())[-1]
            self.assertNotEqual(second['config_fingerprint'],old_fingerprint)
            derive.write_text(derive.read_text(encoding='utf-8')+'\nChanged derivation teaching requirement',encoding='utf-8')
            self.prep()
            self.assertEqual(len(self.m['papers']),3)
            current=list(self.m['papers'].values())[-1]
            self.assertNotEqual(current['config_fingerprint'],second['config_fingerprint'])
            current['assets']=copy.deepcopy(first['assets']);current['visual_plan_path']=first['visual_plan_path']
            e.commit(args,self.out,self.m,current)
            before_content=current['config_fingerprint'];before_render=current['render_fingerprint']
            css=isolated/'assets/style.css';css.write_text(css.read_text(encoding='utf-8')+'\n/* renderer-only change */',encoding='utf-8')
            self.prep()
            self.assertEqual(len(self.m['papers']),3)
            self.assertEqual(current['config_fingerprint'],before_content)
            self.assertNotEqual(current['render_fingerprint'],before_render)
            self.assertEqual(self.m['last_run']['skipped'],1)

    def test_v305_roles_repeated_and_no_old_h3_quota(self):
        row,args,_,_=self.fixture();source=Path(args.markdown).read_text(encoding='utf-8')
        self.assertEqual(v3.content(source,'read')[0],[])
        self.assertTrue(v3.content(source.replace('前置知识','未支持章节'),'read')[0])
        source=source.replace('## 08 创新点与贡献','## 08 实验设计与结果｜第二实验\n\n解释。\n\n## 09 创新点与贡献').replace('## 09 全文总结','## 10 全文总结')
        self.assertEqual(v3.content(source,'read')[0],[])

    def test_v306_lists_cannot_replace_teaching_visual(self):
        row,args,_,_=self.fixture();plan=e.readjson(self.out/row['visual_plan_path']);plan['visuals'][0]['asset_path']=plan['visuals'][1]['asset_path'];e.writejson(self.out/row['visual_plan_path'],plan)
        with self.assertRaises(ValueError):e.commit(args,self.out,self.m,row)

    def test_v307_registered_but_unreferenced_rejected(self):
        row,args,_,_=self.fixture();source=Path(args.markdown);source.write_text(re.sub(r'!\[[^]]*\]\([^)]*\)','',source.read_text(encoding='utf-8')),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'visual'):e.commit(args,self.out,self.m,row)

    def test_v308_empty_formula_inventory_requires_reason(self):
        row,_,plan,_=self.fixture();self.assertEqual(v3.plan_errors(plan,row),[])
        plan['exceptions']=[];self.assertTrue(v3.plan_errors(plan,row))

    def test_v309_duplicate_paths_do_not_create_independent_assets(self):
        row,args,_,_=self.fixture();e.commit(args,self.out,self.m,row)
        self.assertEqual(len(set(row['asset_paths'])),2)

    def test_v310_invalid_image_bytes_and_traversal(self):
        for data in (b'',b'not PNG',b'GIF89a'):
            with self.assertRaises(ValueError):v3.decode(data)
        row,_,_,_=self.fixture();meta=self.root/'bad.json';e.writejson(meta,dict(kind='explanatory',subtype='concept',basis='test',generator='programmatic',source_label='test',bbox=None,asset_path='../escape.png'))
        with self.assertRaisesRegex(ValueError,'traversal'):v3.register(e,self.args(metadata=str(meta),file=str(self.root/'V1.png'),plan_id='V1'),self.out,self.m,row)

    def test_v311_wrong_source_identity_rejected(self):
        row,_,_,_=self.fixture();meta=e.readjson(self.root/'V2.json');meta['source_sha256']='0'*64;e.writejson(self.root/'V2.json',meta)
        with self.assertRaisesRegex(ValueError,'hash'):v3.register(e,self.args(metadata=str(self.root/'V2.json'),file=str(self.root/'V2.png'),plan_id='V2'),self.out,self.m,row)

    def test_v312_registered_bytes_restore_without_generator_execution(self):
        row,_,_,_=self.fixture();asset=row['assets'][0];path=self.out/asset['asset_path'];path.unlink();e.recover_assets(self.out,row)
        self.assertEqual(e.filehash(path),asset['sha256'])

    def test_v313_vertical_html_preserves_paragraph_image_order(self):
        source='# T\n\n## 01 核心机制｜过程\n\nBEFORE\n\n![image](assets/a.png)\n\nAFTER\n'
        body=e.render(source,profile=3)
        self.assertLess(body.index('BEFORE'),body.index('<img'));self.assertLess(body.index('<img'),body.index('AFTER'))
        self.assertNotIn('class="layout-',body)

    def test_v314_code_not_counted_as_roles_or_images_or_math(self):
        source='# T\n\n~~~text\n## 01 前置知识\n![x](assets/absent.png)\n$x$\n~~~\n'
        self.assertEqual(v3.units(source),[]);self.assertEqual(e.image_paths(source),[])
        self.assertNotIn('<math',e.render(source,profile=3))

    def test_v315_failures_and_interrupted_states_remain_honest(self):
        row=self.prep();row['status']='running';e.save(self.out,self.m)
        self.assertEqual(next(iter(e.manifest(self.out)['papers'].values()))['status'],'interrupted')

    def test_v316_fake_booleans_and_semantic_failure_rejected(self):
        row,args,_,qa=self.fixture();qa['content_review_notes']=[];e.writejson(args.qa,qa)
        with self.assertRaisesRegex(ValueError,'detailed note'):e.commit(args,self.out,self.m,row)
        self.assertTrue(v3.qa_errors(dict(schema_version=3,content_review=dict.fromkeys(v3.CONTENT,True),checks=dict.fromkeys(v3.CHECKS,True)),'read'))

    def test_v317_full_commit_package_portable_and_limited_visual(self):
        row,args,_,qa=self.fixture();qa['checks']['visual_narrow']=False;qa['limitations']=['Narrow viewport not checked']
        next(n for n in qa['content_review_notes'] if n['check']=='visual_narrow')['status']='not_checked';e.writejson(args.qa,qa)
        e.commit(args,self.out,self.m,row);self.assertEqual(row['status'],'completed_with_limitations')
        e.package(self.out,self.m,self.out/'portable.zip');self.assertTrue((self.out/'portable.zip').is_file())

    def test_v318_unicode_paths_work_on_actual_windows_host(self):
        row=self.prep();self.assertTrue((self.out/row['cache_path']/'pages.json').exists())

    def test_v319_untrusted_html_is_escaped(self):
        self.assertNotIn('<script>',e.render('# T\n\n<script>alert(1)</script>',profile=3))

    def test_v320_coverage_passes_without_arbitrary_image_count(self):
        row,args,_,_=self.fixture();e.commit(args,self.out,self.m,row)
        self.assertEqual(row['status'],'completed');self.assertEqual(e.check_report(self.out,row),[])

    def test_v316_reasoned_not_applicable_is_not_unperformed(self):
        row,args,_,qa=self.fixture();qa['checks']['offline']=False
        note=next(n for n in qa['content_review_notes'] if n['check']=='offline');note.update(status='not_applicable',reason='Synthetic unit fixture does not test a browser; explicitly N/A in this fixture only')
        e.writejson(args.qa,qa);e.commit(args,self.out,self.m,row)
        self.assertEqual(row['status'],'completed')

    def test_v303_same_mode_configs_preserve_manual_first_revision(self):
        first,args,_,_=self.fixture();e.commit(args,self.out,self.m,first)
        path=self.out/first['md_path'];path.write_text(path.read_text(encoding='utf-8')+'\n手工内容。\n',encoding='utf-8');before=e.filehash(path)
        context=self.root/'new-context.txt';context.write_text('New context')
        self.prep(research_context=str(context))
        self.assertEqual(len(self.m['papers']),2);self.assertEqual(e.filehash(path),before)
        self.assertNotEqual(list(self.m['papers'].values())[0]['job_id'],list(self.m['papers'].values())[1]['job_id'])
