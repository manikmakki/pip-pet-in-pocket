"""Shared recursive cross-language fixture comparison."""
import math


def compare_json(test, actual, expected, path='root', absolute=1e-11):
    if isinstance(expected, dict):
        test.assertIsInstance(actual, dict, path)
        test.assertEqual(set(actual), set(expected), path)
        for key in expected: compare_json(test,actual[key],expected[key],path+'.'+key,absolute)
    elif isinstance(expected,list):
        test.assertEqual(len(actual),len(expected),path)
        for i,(a,b) in enumerate(zip(actual,expected)):compare_json(test,a,b,f'{path}[{i}]',absolute)
    elif isinstance(expected,(int,float)) and not isinstance(expected,bool):
        test.assertTrue(math.isclose(actual,expected,rel_tol=1e-12,abs_tol=absolute),f'{path}: {actual} != {expected}')
    else:test.assertEqual(actual,expected,path)
