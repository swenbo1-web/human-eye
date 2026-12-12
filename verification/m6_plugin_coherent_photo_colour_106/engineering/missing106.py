"""B, without a reference. Reuse the ordinary calls made on the 105 no-source test."""
from argparse import ArgumentParser
from ordinary106 import launch
from ordinary105 import baseline


def missing(owner,client,folder,lane,result,call,box,before):
    baseline(owner,client,folder,lane,result,call,box,before)
    result['status']='no_registered_reference'


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('commit')
    opt=cli.parse_args()
    launch(opt.generation,'lee','none',missing,opt.commit,'product_B2','read')
