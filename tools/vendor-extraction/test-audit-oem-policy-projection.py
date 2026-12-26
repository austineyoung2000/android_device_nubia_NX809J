#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('probe', Path(__file__).with_name('audit-oem-policy-projection.py'))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.old = probe.GROUPS
        probe.GROUPS = {'example':('demo demo_exec demo_service','')}
        self.stock = [
            '(type demo)', '(type demo_exec)', '(type demo_service)',
            '(typeattributeset domain (demo unrelated))',
            '(typeattributeset exec_type (demo_exec unrelated_exec))',
            '(typeattribute base_typeattr_7_202504)',
            '(typeattributeset base_typeattr_7_202504 (and (domain) (not (demo))))',
            '(allow demo sysfs_202504 (file (read)))',
            '(neverallow base_typeattr_7_202504 demo_service (service_manager (add)))',
            '(allow unrelated sysfs_202504 (file (write)))',
        ]
        self.source = ['(type sysfs)', '(type sysfs_block)', '(typeattribute sysfs_202604)']
    def tearDown(self):
        probe.GROUPS=self.old
    def test_exact_mapping_and_constraint(self):
        c,i=probe.project(self.stock,self.source,{'sysfs_202504':['(sysfs)']},{'sysfs_202604':['(sysfs)']},['example'])
        self.assertIn('(allow demo sysfs_202604 (file (read)))',c)
        self.assertIn('(neverallow nx809j_projection_base_typeattr_7_202504 demo_service',c)
        self.assertIn('(typeattributeset domain (demo))',c)
        self.assertNotIn('unrelated',c)
        self.assertEqual(i['mapping_changes'],{})
    def test_changed_mapping_uses_exact_historical_set(self):
        c,i=probe.project(self.stock,self.source,{'sysfs_202504':['(sysfs sysfs_block)']},{'sysfs_202604':['(sysfs)']},['example'])
        self.assertIn('(typeattributeset nx809j_projection_sysfs_202504 (sysfs sysfs_block))',c)
        self.assertIn('(allow demo nx809j_projection_sysfs_202504',c)
        self.assertIn('sysfs_202504',i['mapping_changes'])
    def test_translation_preserves_historical_set(self):
        c,_=probe.project(self.stock,self.source,{'sysfs_202504':['(sysfs sysfs_block)']},{'sysfs_202604':['(sysfs)']},['example'])
        out=probe.te_statements(c)
        self.assertIn('attribute nx809j_stock_health_sysfs;',out)
        self.assertIn('typeattribute sysfs nx809j_stock_health_sysfs;',out)
        self.assertIn('typeattribute sysfs_block nx809j_stock_health_sysfs;',out)
        self.assertIn('allow demo nx809j_stock_health_sysfs:file { read };',out)
        self.assertIn('neverallow { domain -demo } demo_service:service_manager { add };',out)
    def test_unavailable_mapping_stops(self):
        with self.assertRaises(ValueError):
            probe.project(self.stock,self.source,{'sysfs_202504':['(sysfs missing)']},{'sysfs_202604':['(sysfs)']},['example'])
if __name__=='__main__':
    unittest.main()
