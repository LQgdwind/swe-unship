"""Versioned evaluator-owned repairs for confirmed SWE-Milestone contracts.

No submitted production implementation is rewritten. Mixed Rust source files
are edited only inside named test functions. Unexpected anchors fail closed.
This module is also copied into revision task payloads (stdlib only).
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

VERSION = 'milestone-contract-repair-v2'
SUPPORTED_VERSIONS = {'milestone-contract-repair-v1', VERSION}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace_once(text, old, new):
    if old not in text and new in text:
        return text
    if text.count(old) != 1:
        raise ValueError('Contract repair anchor mismatch: ' + old[:120])
    return text.replace(old, new, 1)


def function_region(text, name):
    """Rust test body up to the next same-indent test/declaration boundary."""
    match = re.search(r'^(?P<indent>[ \t]*)(?:pub )?fn ' + re.escape(name) + r'\(', text, re.M)
    if not match:
        return None
    tail = text[match.end():]
    boundary = re.search(r'^' + re.escape(match['indent']) + r'(?:#\[|(?:pub )?fn |\})', tail, re.M)
    # The first same-indent closing brace belongs to this function.
    if not boundary:
        raise ValueError('Unterminated test: ' + name)
    end = match.end() + boundary.start()
    if tail[boundary.start():].lstrip().startswith('}'):
        end += len(match['indent']) + 1
    return match.start(), end


def edit_test(text, name, transform):
    region = function_region(text, name)
    if region is None:
        return text
    first, last = region
    return text[:first] + transform(text[first:last]) + text[last:]


def repair_text(repo, path, text, policy, milestone='sweflip_final'):
    if milestone not in policy.get('evaluation_stages',['sweflip_final']):
        return text
    stages = policy.get('path_active_stages', {}).get(path)
    if stages is not None and milestone not in stages:
        return text
    if repo == 'dubbo' and path.endswith('/MutinyClientCallsTest.java'):
        # Both overloads are part of the existing RPC utility. Keep request and
        # response/error assertions identical, stub either legal entry point.
        anchor = '            Uni<String> request = Uni.createFrom().item("req");'
        success = '''            mocked.when(() -> StubInvocationUtil.unaryCall(Mockito.eq(invoker), Mockito.eq(method), Mockito.eq("req")))
                    .thenReturn("resp");

'''
        error = '''            mocked.when(() -> StubInvocationUtil.unaryCall(Mockito.eq(invoker), Mockito.eq(method), Mockito.eq("req")))
                    .thenThrow(new RuntimeException("boom"));

'''
        for name, addition in [('testOneToOneSuccess', success), ('testOneToOneThrowsErrorWithMutinyAwait', error)]:
            start = text.find('    void '+name+'()')
            if start < 0:
                continue
            end = text.find('\n    @Test', start+1)
            end = len(text) if end < 0 else end
            body = text[start:end]
            if addition not in body:
                body = replace_once(body, anchor, addition+anchor)
            text = text[:start]+body+text[end:]
    elif repo == 'ripgrep':
        if path == 'crates/printer/src/standard.rs':
            text = edit_test(text, 'regression_after_context_with_match', lambda body: replace_once(
                body, 'let expected = "4:d\\n5-e\\n6:d\\n";',
                'let expected = "4:d\\n5-e\\n6:d\\n7-e\\n8:d\\n9-e\\n10:d\\n11-e\\n";'))
        elif path == 'crates/core/flags/sweflip_preserve.rs':
            old = 'aliases.sort_by_key(|a| a.display_priority().unwrap_or(i16::MAX));'
            new = 'aliases.sort_by_key(|a| (a.display_priority().is_none(), a.display_priority()));'
            if old in text:
                text = replace_once(text, old, new)
            old_desc = 'assert_eq!(a.description(), description);'
            new_desc = 'assert!(!a.description().trim().is_empty(), "empty description for {}", name); let _ = description;'
            if old_desc in text:
                text = replace_once(text, old_desc, new_desc)
        elif path == 'crates/core/flags/sweflip_support.rs':
            old_sec = 'script.split("\\n}").filter(|s| s.contains("RFC 8089 scheme (file://) with host")).collect()'
            new_sec = 'script.split("\\n}").filter(|s| { let ks: Vec<_> = entries(s).into_iter().map(|(n, _)| n).collect(); ks.iter().any(|k| k == "kitty") && ks.iter().any(|k| k == "vscode") && ks.iter().any(|k| k == "textmate") }).collect()'
            if old_sec in text:
                text = replace_once(text, old_sec, new_sec)
            old_var = 'script.split("\\n}").filter(|s| s.contains("requires {line}") && s.contains("wslprefix")).collect()'
            new_var = 'script.split("\\n}").filter(|s| { let ks: Vec<_> = entries(s).into_iter().map(|(n, _)| n).collect(); ks.iter().any(|k| k == "wslprefix") && ks.iter().any(|k| k == "column") && ks.iter().any(|k| k == "line") }).collect()'
            if old_var in text:
                text = replace_once(text, old_var, new_var)
            old_esc = 'Some((name.to_owned(), rest.trim().trim_matches(\'"\').trim_matches(\'\\\'\').to_owned()))'
            new_esc = 'Some((name.to_owned(), rest.trim().trim_matches(\'"\').trim_matches(\'\\\'\').replace("\\\\:", ":")))'
            if old_esc in text:
                text = replace_once(text, old_esc, new_esc)
        elif path == 'crates/printer/src/json.rs':
            def fix_json_after_ctx(body):
                if '.after_context(2)\n            .max_matches(Some(1))' in body:
                    return replace_once(body, 'assert_eq!(got.lines().count(), 5);', 'assert_eq!(got.lines().count(), 10);')
                return body
            text = edit_test(text, 'max_matches_after_context', fix_json_after_ctx)
        elif path == 'tests/regression.rs':
            old = 'eqnice!("d\\ne\\nd\\n", cmd.args(&["-A2", "-m1", "d", "foo"]).stdout());'
            new = 'eqnice!("d\\ne\\nd\\ne\\nd\\ne\\nd\\ne\\n", cmd.args(&["-A2", "-m1", "d", "foo"]).stdout());'
            if 'rgtest!(r1380,' in text:
                text = replace_once(text, old, new)
                extra = '''
    // A new match refreshes the window; a full nonmatching gap still ends it.
    dir.create("bounded", "d\\ne\\nd\\nx\\ny\\noutside\\nd\\n");
    let mut bounded = dir.command();
    eqnice!("d\\ne\\nd\\nx\\ny\\n", bounded.args(&["-A2", "-m1", "d", "bounded"]).stdout());
    dir.create("unextended", "d\\nx\\ny\\noutside\\nd\\n");
    let mut unextended = dir.command();
    eqnice!("d\\nx\\ny\\n", unextended.args(&["-A2", "-m1", "d", "unextended"]).stdout());
'''
                if 'dir.create("bounded"' not in text:
                    text = replace_once(text,new,new+extra)
        elif path == 'crates/searcher/src/line_buffer.rs':
            def buffer(body):
                if 'struct ShortReader' in body:
                    return body
                if 'assert_eq!(rdr.bstr(), "homer\\nlisa\\n");' not in body:
                    raise ValueError('Unexpected buffer_basics1 contract fixture')
                return '''    fn buffer_basics1() {
        use std::cell::Cell;
        use std::io::{self, Read};
        struct ShortReader<'a> {
            remaining: &'a [u8],
            read: &'a Cell<usize>,
            eof: &'a Cell<bool>,
        }
        impl Read for ShortReader<'_> {
            fn read(&mut self, output: &mut [u8]) -> io::Result<usize> {
                let len = output.len().min(3).min(self.remaining.len());
                output[..len].copy_from_slice(&self.remaining[..len]);
                self.remaining = &self.remaining[len..];
                self.read.set(self.read.get() + len);
                self.eof.set(len == 0);
                Ok(len)
            }
        }
        let bytes = "homer\\nlisa\\nmaggie";
        let read = Cell::new(0);
        let eof = Cell::new(false);
        let source = ShortReader { remaining: bytes.as_bytes(), read: &read, eof: &eof };
        let mut linebuf = LineBufferBuilder::new().build();
        let mut rdr = LineBufferReader::new(source, &mut linebuf);
        assert!(rdr.buffer().is_empty());
        assert!(rdr.fill().unwrap());
        // Capacity exceeds this input: short reads must continue through EOF.
        assert_eq!(read.get(), bytes.len());
        assert!(eof.get());
        assert_eq!(rdr.absolute_byte_offset(), 0);
        assert_eq!(&rdr.buffer()[..5], b"homer");
        let mut got = rdr.buffer()[..5].to_vec();
        rdr.consume(5);
        assert_eq!(rdr.absolute_byte_offset(), 5);
        loop {
            got.extend_from_slice(rdr.buffer());
            rdr.consume_all();
            assert_eq!(rdr.absolute_byte_offset(), got.len() as u64);
            if !rdr.fill().unwrap() { break; }
        }
        assert_eq!(got, bytes.as_bytes());
        assert_eq!(rdr.absolute_byte_offset(), bytes.len() as u64);
        assert_eq!(rdr.binary_byte_offset(), None);
    }'''
            text = edit_test(text, 'buffer_basics1', buffer)
    elif repo == 'nushell' and path == 'crates/nu-parser/tests/test_parser.rs':
        for name in ['parse_binary_with_invalid_octal_format', 'parse_binary_with_multi_byte_char']:
            def diagnostic(body):
                old = '''    assert!(matches!(
        working_set.parse_errors.first(),
        Some(ParseError::InvalidBinaryString(_, _))
    ));'''
                new = '''    // Diagnose the invalid literal without prescribing an undocumented enum variant.
    let error_span = working_set.parse_errors.first().unwrap().span();
    let input_span = block.pipelines[0].elements[0].expr.span;
    assert!(input_span.start <= error_span.start);
    assert!(error_span.start < error_span.end);
    assert!(error_span.end <= input_span.end);'''
                # Older stage fixtures may already express the documented contract.
                return replace_once(body, old, new) if 'InvalidBinaryString' in body or new in body else body
            text = edit_test(text, name, diagnostic)
    elif repo == 'navidrome' and path == 'core/mock_library_service.go':
        old = '(&libraryRepositoryWrapper{}).mapError(err)'
        if old in text:
            text = replace_once(text, old, 'sweflipMockMapError(err)')
            text = replace_once(text, 'import (', 'import (\n\t"errors"\n\t"strings"')
            text += '\n' + policy['mock_error_mapper']
    elif repo == 'navidrome' and path.startswith('ui/src/common/SelectLibraryInput.sweflip_') and path.endswith('.test.jsx'):
        old_row = "function row(name) { return screen.getByText(name).closest('[role=\"button\"]') }\nfunction clickRow(name) { fireEvent.click(row(name)) }"
        new_row = (
            "function row(name) { const t = screen.getByText(name); return t.closest('[role=\"button\"], label, li, button') || t.parentElement }\n"
            "function clickRow(name) { const el = row(name); const cb = within(el).queryByRole('checkbox'); fireEvent.click(el.matches('[role=\"button\"]') ? el : (cb || el)) }"
        )
        if old_row in text:
            text = replace_once(text, old_row, new_row)
    elif repo == 'go-zero':
        if path == 'core/logx/logs_test.go':
            for old, new in [('levelInfo', 'InfoLevel'), ('levelError', 'ErrorLevel'), ('levelSevere', 'SevereLevel')]:
                call = 'setupLogLevel('+old+')'
                if call in text:
                    text = re.sub(
                        r'^(?P<indent>[ \t]*)' + re.escape(call),
                        lambda m, n=new: m['indent'] + 'SetLevel(' + n + ')',
                        text,
                        flags=re.M,
                    )
            # Infer the field's type through its public owner, regardless of the
            # unexported/exported name chosen for that nested configuration.
            def field_literal(match):
                fields = re.findall(r'(\w+):\s*([^,\n]+),', match[1])
                if len(fields) != 8:
                    raise ValueError('Unexpected FieldKeys fixture')
                assignments = ' '.join('c.FieldKeys.'+k+' = '+v+';' for k,v in fields)
                return 'func() LogConf { var c LogConf; '+assignments+' return c }().FieldKeys'
            text = re.sub(r'fieldKeyConf\{([^{}]+)\}', field_literal, text)
            # TestLogKey cleanup calls unexported setupFieldKeys(...); reset via the same public MustSetup API used above it.
            text = re.sub(
                r'^(?P<indent>[ \t]+)setupFieldKeys\((?P<arg>.+)\)$',
                lambda m: (
                    f'{m["indent"]}setupOnce = sync.Once{{}}\n'
                    f'{m["indent"]}MustSetup(LogConf{{ServiceName: "any", Mode: "console", Encoding: "json", TimeFormat: timeFormat, FieldKeys: {m["arg"]}}})'
                ),
                text,
                flags=re.M,
            )
            # Match only live (uncommented) statements; upstream [ENV-PATCH] comments
            # may wrap TestDisable in earlier stages such as M001.
            text = re.sub(
                r'^(?P<indent>[ \t]+)assert\.Equal\(t, uint32\(disableLevel\), atomic\.LoadUint32\(&logLevel\)\)$',
                lambda m: (
                    f'{m["indent"]}w := new(mockWriter)\n'
                    f'{m["indent"]}SetWriter(w)\n'
                    f'{m["indent"]}Error("disabled error")\n'
                    f'{m["indent"]}assert.Empty(t, w.String())'
                ),
                text,
                flags=re.M,
            )
        elif path == 'core/logx/writer_test.go' and 'comboWriter{' in text:
            old = '''cw := comboWriter{
		writers: mockWriters,
	}'''
            new = '''cw := sweflipTestCombinedWriter(mockWriters)'''
            text = replace_once(text, old, new).replace('cw.writers', 'mockWriters')
        # Helper lives in logs_test.go, whose imports already include atomic.
        # Only append it once AddWriter exists in this milestone's logx package
        # (earlier stages such as M001 predate AddWriter/comboWriter).
        if (path == 'core/logx/logs_test.go' and '"sync/atomic"' in text
                and 'AddWriter(' in text
                and 'func sweflipTestCombinedWriter(' not in text):
            text += '''
// Construct through the public writer API; concrete aggregate names are private.
func sweflipTestCombinedWriter(writers []Writer) Writer {
    old := Reset()
    oldLevel := atomic.LoadUint32(&logLevel)
    SetLevel(InfoLevel)
    for _, w := range writers { AddWriter(w) }
    combined := Reset()
    writer.Store(old)
    SetLevel(oldLevel)
    return combined
}
'''
    elif repo == 'scikit-learn' and path == 'sklearn/ensemble/tests/test_weight_boosting.py':
        if milestone not in policy['retired_samme_stages']:
            return text
        text = text.replace('from sklearn.ensemble._weight_boosting import _samme_proba\n', '')
        nodes = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == 'test_samme_proba']
        if len(nodes) > 1:
            raise ValueError('Duplicate retired helper test')
        if nodes:
            node = nodes[0]
            lines = text.splitlines(keepends=True)
            del lines[node.lineno-1:node.end_lineno]
            text = ''.join(lines)
    elif repo == 'element-web' and path == 'test/unit-tests/sweflip-dialog-preservation-test.tsx':
        for key, english in policy['preserved_english'].items():
            text = replace_once(text, '_t("bug_reporting|failed_send_logs_causes|'+key+'")', json.dumps(english))
    return text


def apply(root, policy, milestone='sweflip_final'):
    root = Path(root).resolve()
    if policy['version'] not in SUPPORTED_VERSIONS:
        raise ValueError('Unsupported contract repair version')
    changes = []
    for name in policy['paths']:
        path = root/name
        if not path.resolve().is_relative_to(root) or path.is_symlink():
            raise ValueError('Unsafe fixture path: '+name)
        if not path.exists():
            continue
        before = path.read_bytes()
        after = repair_text(policy['repo'], name, before.decode(), policy, milestone).encode()
        if before != after:
            path.write_bytes(after)
            changes.append({'path':name, 'before_sha256':sha(before), 'after_sha256':sha(after)})
    return {'version':VERSION, 'milestone':milestone, 'changes':changes,
            'submitted_production_implementation_rewritten':False}


if __name__ == '__main__':
    print(json.dumps(apply(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()),
                           sys.argv[3] if len(sys.argv)>3 else 'sweflip_final')))
