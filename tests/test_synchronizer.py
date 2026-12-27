<<<<<<< HEAD
import json
=======
>>>>>>> 924c018bb9d3b9a1b24429220c489c7d4c45079e
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

<<<<<<< HEAD
from aepp import catalog, classmanager, fieldgroupmanager, identity, schema, schemamanager, synchronizer
=======
from aepp import classmanager, fieldgroupmanager, identity, schema, schemamanager, synchronizer
>>>>>>> 924c018bb9d3b9a1b24429220c489c7d4c45079e


@pytest.fixture
def class_sync(monkeypatch):
    sync = synchronizer.Synchronizer.__new__(synchronizer.Synchronizer)
    sync.baseConfig = 'source'
    sync.baseSandbox = 'source'
    sync.localfolder = None
    sync.dict_targetsConfig = {'first': 'first', 'second': 'second'}
    sync.flush_cache()
    base_class = classmanager.ClassManager.__new__(classmanager.ClassManager)
    base_class.title = 'Custom Class'
    base_class.id = 'tenant/class'
    base_class.behavior = 'https://ns.adobe.com/xdm/data/record'
    base_class.aepclass = {'title': base_class.title, '$id': base_class.id}
    manager_calls = Mock()

    def initialize_class(manager, aepclass=None, title=None, behavior=None, config=None, **kwargs):
        manager_calls(aepclass, title=title, behavior=behavior, config=config, **kwargs)
        manager.title = title or base_class.title
        manager.id = aepclass or f'{config}/class'
        manager.behavior = behavior or base_class.behavior
        manager.aepclass = {'title': manager.title, '$id': manager.id}
        manager.createClass = Mock(return_value={'$id': manager.id})

    monkeypatch.setattr(classmanager.ClassManager, '__init__', initialize_class)
    schema_api = Mock()
    schema_api.data.classes_id = {base_class.title: 'target/class'}
    schema_factory = Mock(return_value=schema_api)
    monkeypatch.setattr(schema, 'Schema', schema_factory)
    return SimpleNamespace(
        sync=sync,
        base_class=base_class,
        schema_api=schema_api,
        schema_factory=schema_factory,
        manager_calls=manager_calls,
    )


@pytest.mark.parametrize('exists', [True, False])
def test_class_sync_reuses_cached_targets(class_sync, exists):
    if not exists:
        class_sync.schema_api.data.classes_id = {}

    class_sync.sync.__syncClass__(class_sync.base_class)
    cached = {
        target: components['class'][class_sync.base_class.title]
        for target, components in class_sync.sync.dict_targetComponents.items()
    }
    class_sync.sync.__syncClass__(class_sync.base_class)

    assert class_sync.schema_factory.call_count == 2
    assert class_sync.schema_api.getClasses.call_count == 2
    assert class_sync.manager_calls.call_count == 2
    for target, manager in cached.items():
        assert class_sync.sync.dict_targetComponents[target]['class'][manager.title] is manager
        assert manager.createClass.call_count == (0 if exists else 1)


def test_class_sync_force_rechecks_cached_targets(class_sync):
    class_sync.sync.__syncClass__(class_sync.base_class)
    class_sync.sync.__syncClass__(class_sync.base_class, force=True)

    assert class_sync.schema_api.getClasses.call_count == 4
    assert class_sync.manager_calls.call_count == 4


def test_class_sync_only_resolves_uncached_targets(class_sync):
    cached = Mock(spec=classmanager.ClassManager)
    class_sync.sync.dict_targetComponents['first']['class'][class_sync.base_class.title] = cached

    class_sync.sync.__syncClass__(class_sync.base_class)

    class_sync.schema_factory.assert_called_once_with(config='second')
    class_sync.manager_calls.assert_called_once()
    assert class_sync.sync.dict_targetComponents['first']['class'][class_sync.base_class.title] is cached


@pytest.mark.parametrize('cached_source', [True, False])
@pytest.mark.parametrize('force', [False, True])
def test_fieldgroup_sync_reuses_source_classes(class_sync, monkeypatch, cached_source, force):
    if cached_source:
        class_sync.sync.dict_baseComponents['class'][class_sync.base_class.title] = class_sync.base_class
    fieldgroup = Mock(spec=fieldgroupmanager.FieldGroupManager)
    fieldgroup.title = 'Shared Field Group'
    fieldgroup.description = 'Description'
    builtin_class = 'https://ns.adobe.com/xdm/context/profile'
    fieldgroup.classIds = [class_sync.base_class.id, builtin_class]
    fieldgroup.tenantId = '_tenant'
    fieldgroup.metaExtend = None
    fieldgroup.to_dataframe.return_value = pd.DataFrame(columns=['path', 'origin'])
    fieldgroup.getDataTypePaths.return_value = {}
    class_sync.schema_api.data.fieldGroups_altId = {fieldgroup.title: 'target/fieldgroup'}
    target_fieldgroups = []
    for target in class_sync.sync.dict_targetsConfig:
        target_fieldgroup = Mock(spec=fieldgroupmanager.FieldGroupManager)
        target_fieldgroup.id = f'{target}/fieldgroup'
        target_fieldgroup.description = fieldgroup.description
        target_fieldgroup.classIds = ['target/class', builtin_class]
        target_fieldgroup.schemaAPI = Mock()
        target_fieldgroup.EDITABLE = False
        target_fieldgroup.to_dataframe.return_value = fieldgroup.to_dataframe.return_value
        target_fieldgroup.getDataTypePaths.return_value = {}
        class_sync.sync.dict_targetComponents[target]['fieldgroup'][fieldgroup.title] = target_fieldgroup
        target_fieldgroups.append(target_fieldgroup)
    sync_classes = Mock(wraps=class_sync.sync.__syncClass__)
    monkeypatch.setattr(class_sync.sync, '__syncClass__', sync_classes)

    class_sync.sync.__syncFieldGroup__(fieldgroup, force=force)
    source_manager = class_sync.sync.dict_baseComponents['class'][class_sync.base_class.title]
    class_sync.sync.__syncFieldGroup__(fieldgroup, force=force)

    assert sync_classes.call_count == 2
    for sync_call in sync_classes.call_args_list:
        assert sync_call.args[0] is source_manager
        assert sync_call.kwargs['force'] is force
    source_calls = [
        manager_call for manager_call in class_sync.manager_calls.call_args_list
        if manager_call.kwargs['config'] == 'source'
    ]
    assert len(source_calls) == (0 if cached_source else 1)
    if cached_source:
        assert source_manager is class_sync.base_class
    else:
        assert source_calls[0].kwargs['sandbox'] == 'source'
    assert class_sync.schema_api.getClasses.call_count == (4 if force else 2)
    for target_fieldgroup in target_fieldgroups:
        if force:
            target_fieldgroup.schemaAPI.extendFieldGroup.assert_called_with(
                target_fieldgroup.id, ['target/class', builtin_class]
            )
        else:
            target_fieldgroup.schemaAPI.extendFieldGroup.assert_not_called()


@pytest.fixture(params=['xdm:descriptorIdentity', 'xdm:descriptorReferenceIdentity'])
def identity_sync(monkeypatch, request):
    sync = synchronizer.Synchronizer.__new__(synchronizer.Synchronizer)
    sync.baseConfig = 'source'
    sync.baseSandbox = 'source'
    sync.localfolder = None
    sync.dict_targetsConfig = {'first': 'first', 'second': 'second'}
    sync.flush_cache()
    source_identity = {
        'code': 'CUSTOMERID', 'name': 'Customer ID',
        'namespaceType': 'Custom', 'idType': 'CROSS_DEVICE',
    }
    namespace_field = (
        'xdm:namespace' if request.param == 'xdm:descriptorIdentity'
        else 'xdm:identityNamespace'
    )
    source_descriptor = {
        '@id': 'source-descriptor', '@type': request.param,
        'xdm:sourceProperty': '/_tenant/CustomerId',
        namespace_field: source_identity['code'], 'xdm:isPrimary': True,
    }
    base_schema = Mock(spec=schemamanager.SchemaManager)
    base_schema.title = 'Source Schema'
    base_schema.getDescriptors.return_value = [source_descriptor]
    connections = {'source': Mock()}
    connections['source'].getIdentities.return_value = [source_identity]
    targets = {}
    namespaces = {}
    for target, code in {'first': 'CustomerId', 'second': 'customerID'}.items():
        namespaces[target] = {**source_identity, 'code': code, 'id': f'{target}-namespace'}
        connections[target] = Mock()
        connections[target].getIdentities.return_value = [namespaces[target]]
        connections[target].createIdentity.return_value = namespaces[target]
        manager = schemamanager.SchemaManager.__new__(schemamanager.SchemaManager)
        manager.id = f'{target}/schema'
        manager.title = f'{target} schema'
        manager.sandbox = target
        manager.DESCRIPTOR_TYPES = [request.param]
        manager.getDescriptors = Mock(return_value=[])
        manager.createDescriptor = Mock(
            side_effect=lambda descriptor: {**descriptor, '@id': 'target-descriptor'}
        )
        targets[target] = manager
    monkeypatch.setattr(identity, 'Identity', Mock(side_effect=lambda config: connections[config]))
    monkeypatch.setattr(schema, 'Schema', Mock())
    return SimpleNamespace(
        sync=sync, base_schema=base_schema, targets=targets, connections=connections,
        namespaces=namespaces, namespace_field=namespace_field,
        source_identity=source_identity, source_descriptor=source_descriptor,
    )


@pytest.mark.parametrize('target_state', ['existing', 'created', 'cached'])
def test_identity_descriptors_use_target_namespace_code(identity_sync, target_state):
    for target in identity_sync.targets:
        if target_state == 'created':
            identity_sync.connections[target].getIdentities.return_value = []
        elif target_state == 'cached':
            identity_sync.sync.dict_targetComponents[target]['identities']['customerid'] = (
                identity_sync.namespaces[target]
            )

    for target, manager in identity_sync.targets.items():
        result = identity_sync.sync.__syncDescriptor__(identity_sync.base_schema, manager)
        descriptor = manager.createDescriptor.call_args.args[0]
        assert descriptor[identity_sync.namespace_field] == identity_sync.namespaces[target]['code']
        assert descriptor['xdm:sourceProperty'] == '/_tenant/CustomerId'
        if identity_sync.namespace_field == 'xdm:namespace':
            assert descriptor['xdm:isPrimary'] is True
        assert identity_sync.sync.dict_targetComponents[target]['identities']['customerid'] is (
            identity_sync.namespaces[target]
        )
        if target_state == 'created':
            submitted = identity_sync.connections[target].createIdentity.call_args.kwargs['dict_identity']
            assert submitted['code'] == identity_sync.source_identity['code']
        manager.getDescriptors.return_value = result
        assert identity_sync.sync.__syncDescriptor__(identity_sync.base_schema, manager) == result
        manager.createDescriptor.assert_called_once()

    for target in identity_sync.targets:
        connection = identity_sync.connections[target]
        assert connection.getIdentities.call_count == (0 if target_state == 'cached' else 1)
        assert connection.createIdentity.call_count == (1 if target_state == 'created' else 0)


def test_identity_descriptor_sync_reuses_existing_descriptors(identity_sync):
    for target, manager in identity_sync.targets.items():
        existing = {
            **identity_sync.source_descriptor, '@id': f'{target}-existing',
            identity_sync.namespace_field: identity_sync.namespaces[target]['code'],
        }
        manager.getDescriptors.return_value = [existing]

        assert identity_sync.sync.__syncDescriptor__(identity_sync.base_schema, manager) == [existing]
        manager.createDescriptor.assert_not_called()
<<<<<<< HEAD
        identity_sync.connections[target].createIdentity.assert_not_called()

@pytest.mark.parametrize('force', [False, True])
def test_sync_all_creates_missing_dataset_with_existing_schema(monkeypatch, tmp_path, force):
    schema_dir = tmp_path / 'schema'
    dataset_dir = tmp_path / 'dataset'
    schema_dir.mkdir()
    dataset_dir.mkdir()
    source_schema = {'title': 'Orders', '$id': 'source/schema'}
    source_dataset = {'name': 'Orders dataset', 'schemaRef': {'id': 'source/schema'}}
    (schema_dir / 'orders.json').write_text(json.dumps(source_schema), encoding='utf-8')
    (dataset_dir / 'orders.json').write_text(json.dumps(source_dataset), encoding='utf-8')

    sync = synchronizer.Synchronizer.__new__(synchronizer.Synchronizer)
    sync.baseConfig = None
    sync.baseSandbox = 'source'
    sync.localfolder = [tmp_path]
    sync.schemaFolder = [schema_dir]
    sync.datasetFolder = [dataset_dir]
    sync.identityFolder = [tmp_path / 'identity']
    sync.dict_tag_name_id = {}
    sync.dict_targetsConfig = {'target': 'target'}
    sync.flush_cache()

    source_manager = SimpleNamespace(title='Orders', id='source/schema')
    manager_factory = Mock(return_value=source_manager)
    monkeypatch.setattr(schemamanager, 'SchemaManager', manager_factory)
    target_manager = SimpleNamespace(id='target/schema')

    def sync_schema(manager, **kwargs):
        assert manager is source_manager
        sync.dict_targetComponents['target']['schema']['Orders'] = target_manager

    sync_schema_mock = Mock(side_effect=sync_schema)
    monkeypatch.setattr(sync, '__syncSchema__', sync_schema_mock)
    target_schema = Mock()
    target_schema.data.schemas_altId = {'Orders': 'target:orders'}
    target_schema.data.schemas_id = {'Orders': 'target/schema'}
    monkeypatch.setattr(schema, 'Schema', Mock(return_value=target_schema))
    created_dataset = {'name': 'Orders dataset', 'id': 'target-dataset'}
    target_catalog = Mock()
    target_catalog.getDataSets.side_effect = [[], [created_dataset]]
    monkeypatch.setattr(catalog, 'Catalog', Mock(return_value=target_catalog))

    sync.syncAll(force=force)

    assert sync.syncIssues == []
    target_catalog.createDataSet.assert_called_once_with(
        name='Orders dataset', schemaId='target/schema', unifiedTags=[],
    )
    assert sync.dict_targetComponents['target']['datasets']['Orders dataset'] == {
        'target-dataset': created_dataset,
    }
    assert sync_schema_mock.call_count == (2 if force else 1)
    if force:
        manager_factory.assert_called_with(
            'source/schema', config=None, localFolder=[tmp_path], sandbox='source',
        )
        sync_schema_mock.assert_called_with(source_manager, verbose=False, force=True)
=======
        identity_sync.connections[target].createIdentity.assert_not_called()
>>>>>>> 924c018bb9d3b9a1b24429220c489c7d4c45079e
